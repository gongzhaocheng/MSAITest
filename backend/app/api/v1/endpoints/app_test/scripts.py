"""APP 自动化用例 CRUD 端点（项目域，P2）

/projects/{project_id}/app/scripts：列表 / 创建 / 详情 / 更新 / 删除。
用例载体 = Midscene YAML（tasks 段为回放输入），录制操作台把回收的
YAML flow 存进来；执行记录列表也挂本前缀（经 script 归属项目）。

两层门禁（RBAC）：require_permission(app_test:*)（系统级）+
require_project_access（项目二元门禁）+ 归属断言（防 IDOR，同 web_test 先例）。
"""

from pathlib import Path
from typing import Annotated, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_core.llm_client import build_llm_from_config
from app.core import deps
from app.core.response import ResponseModel, page_response, success_response
from app.crud.auth.user_llm_config import crud_user_llm_config
from app.models.auth.user_llm_config import ModelType
from app.services.app_test import yaml_generator
from app.crud.app_test import crud_app_execution, crud_app_script
from app.models.auth.user import User
from app.schemas.app_test import (
    AppExecutionOut,
    AppScriptBatchCategory,
    AppScriptBatchDelete,
    AppScriptCreate,
    AppScriptOut,
    AppScriptUpdate,
)
from app.utils.project_permission import require_project_access

router = APIRouter()

_ALLOWED_STATUS = {"draft", "active", "disabled"}
_ALLOWED_PLATFORM = {"android", "harmony", "ios"}


async def _ensure_script_in_project(
    db: AsyncSession, *, project_id: int, script_id: int, user_id: int
):
    """项目成员校验 + 用例归属断言（防跨项目 IDOR，不符按 404）。"""
    await require_project_access(db, project_id, user_id)
    script = await crud_app_script.get_in_project(db, project_id, script_id)
    if script is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="用例不存在")
    return script


@router.get("", summary="用例列表")
async def list_scripts(
    project_id: int,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:view"))],
    keyword: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    platform: Optional[str] = Query(None, description="android/harmony/ios"),
    category: Optional[str] = Query(None, description="分类过滤"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    await require_project_access(db, project_id, current_user.id)
    items, total = await crud_app_script.get_list(
        db,
        project_id,
        keyword=keyword,
        status=status_filter,
        platform=platform if platform in _ALLOWED_PLATFORM else None,
        category=category,
        skip=(page - 1) * page_size,
        limit=page_size,
    )
    return page_response(
        items=[AppScriptOut.model_validate(s).model_dump(mode="json") for s in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    summary="创建用例",
    response_model=ResponseModel[AppScriptOut],
)
async def create_script(
    project_id: int,
    body: AppScriptCreate,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:create"))],
):
    await require_project_access(db, project_id, current_user.id)
    if body.status not in _ALLOWED_STATUS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="status 只支持 draft/active/disabled"
        )
    if body.platform not in _ALLOWED_PLATFORM:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="platform 只支持 android/harmony/ios"
        )
    script = await crud_app_script.create(
        db,
        project_id=project_id,
        name=body.name,
        yaml_content=body.yaml_content,
        platform=body.platform,
        target_app=body.target_app,
        category=body.category,
        description=body.description,
        status=body.status,
        created_by=current_user.id,
    )
    return ResponseModel(data=AppScriptOut.model_validate(script), message="用例已创建")


@router.post(
    "/ai-import",
    summary="智能导入 Excel：LLM 读取内容生成 App 用例（Midscene YAML）",
)
async def ai_import_scripts(
    project_id: int,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:create"))],
    file: Annotated[UploadFile, File(description="Excel（.xlsx）")],
    target_app: Annotated[Optional[str], Form()] = None,
    platform: Annotated[str, Form()] = "android",
):
    """解析 Excel（用例编号/模块/测试内容）→ 分批 LLM 生成 YAML → 落库。

    单次上限 60 行；模型失败或结构不合规的行自动降级为单 aiAct 用例。
    """
    await require_project_access(db, project_id, current_user.id)
    if platform not in _ALLOWED_PLATFORM:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="platform 只支持 android/harmony/ios"
        )
    filename = (file.filename or "").lower()
    if not filename.endswith((".xlsx", ".xlsm")):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="仅支持 .xlsx 文件")
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="文件超过 10MB")

    rows = yaml_generator.parse_excel_rows(raw)
    if not rows:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="未识别到表头：需要包含「用例编号 / 模块 / 测试内容」等列",
        )

    cfg = await crud_user_llm_config.get_default(
        db, user_id=current_user.id, model_type=ModelType.TEXT
    )
    if cfg is None or not cfg.is_active:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="未配置可用的文本大模型，请先在「大模型配置」中添加",
        )

    llm = build_llm_from_config(cfg)
    items = await yaml_generator.generate_items(
        llm, rows, target_app or yaml_generator.DEFAULT_TARGET
    )

    existing, _ = await crud_app_script.get_list(db, project_id, skip=0, limit=1000)
    used = {s.name for s in existing}
    created = degraded = 0
    errors: list[str] = []
    for item in items:
        base = item["name"]
        name = base
        n = 2
        while name in used:
            name = f"{base} ({n})"
            n += 1
        used.add(name)
        try:
            await crud_app_script.create(
                db,
                project_id=project_id,
                name=name,
                yaml_content=item["yaml"],
                platform=platform,
                target_app=(target_app or None),
                description=f"AI 生成（Excel 智能导入）· 来源编号 {item['code'] or '-'}",
                status="active",
                created_by=current_user.id,
            )
            created += 1
            if item["degraded"]:
                degraded += 1
        except Exception as exc:  # noqa: BLE001 —— 单条失败不影响整批
            errors.append(f"{name}: {exc}")

    return ResponseModel(
        data={
            "total": len(rows),
            "created": created,
            "degraded": degraded,
            "failed": len(errors),
            "errors": errors[:10],
            "model": getattr(cfg, "model", None),
        },
        message=(
            f"已生成 {created} 条 App 用例"
            + (f"，其中 {degraded} 条为降级模板" if degraded else "")
        ),
    )


@router.post(
    "/yaml-import",
    summary="导入 YAML 文件：每个 task 生成一条 App 用例",
)
async def yaml_import_scripts(
    project_id: int,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:create"))],
    file: Annotated[UploadFile, File(description="YAML（.yaml/.yml）")],
    platform: Annotated[str, Form()] = "android",
    status_value: Annotated[str, Form(alias="status")] = "active",
):
    """直接导入 Midscene YAML：不调用大模型，按 task 拆分成用例（UTF-8，≤2MB）。"""
    await require_project_access(db, project_id, current_user.id)
    if platform not in _ALLOWED_PLATFORM:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="platform 只支持 android/harmony/ios"
        )
    if status_value not in _ALLOWED_STATUS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="status 只支持 draft/active/disabled"
        )
    filename = (file.filename or "").lower()
    if not filename.endswith((".yaml", ".yml")):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="仅支持 .yaml/.yml 文件")
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="文件超过 2MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="文件需为 UTF-8 编码"
        ) from None

    fallback = Path(filename).stem or "导入用例"
    try:
        items = yaml_generator.parse_yaml_import(text, fallback_name=fallback)
    except yaml_generator.YamlImportError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    existing, _ = await crud_app_script.get_list(db, project_id, skip=0, limit=1000)
    used = {s.name for s in existing}
    created = 0
    names: list[str] = []
    errors: list[str] = []
    for item in items:
        base = item["name"]
        name = base
        n = 2
        while name in used:
            name = f"{base} ({n})"
            n += 1
        used.add(name)
        try:
            await crud_app_script.create(
                db,
                project_id=project_id,
                name=name,
                yaml_content=item["yaml"],
                platform=platform,
                target_app=None,
                description="YAML 文件导入",
                status=status_value,
                created_by=current_user.id,
            )
            created += 1
            names.append(name)
        except Exception as exc:  # noqa: BLE001 —— 单条失败不影响整批
            errors.append(f"{name}: {exc}")

    return success_response(
        data={
            "total": len(items),
            "created": created,
            "failed": len(errors),
            "names": names[:20],
            "errors": errors[:10],
        },
        message=f"已导入 {created} 条 App 用例",
    )


@router.get("/categories", summary="项目内已使用的用例分类")
async def list_script_categories(
    project_id: int,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:view"))],
):
    await require_project_access(db, project_id, current_user.id)
    items = await crud_app_script.list_categories(db, project_id)
    return success_response(data={"items": items})


@router.get(
    "/{script_id}",
    summary="用例详情",
    response_model=ResponseModel[AppScriptOut],
)
async def get_script(
    project_id: int,
    script_id: int,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:view"))],
):
    script = await _ensure_script_in_project(
        db, project_id=project_id, script_id=script_id, user_id=current_user.id
    )
    return ResponseModel(data=AppScriptOut.model_validate(script))


@router.put(
    "/{script_id}",
    summary="更新用例",
    response_model=ResponseModel[AppScriptOut],
)
async def update_script(
    project_id: int,
    script_id: int,
    body: AppScriptUpdate,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:edit"))],
):
    script = await _ensure_script_in_project(
        db, project_id=project_id, script_id=script_id, user_id=current_user.id
    )
    changes = body.model_dump(exclude_unset=True)
    if "category" in changes:
        cat = (changes["category"] or "").strip()
        changes["category"] = cat or None
    if "status" in changes and changes["status"] not in _ALLOWED_STATUS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="status 只支持 draft/active/disabled"
        )
    if "platform" in changes and changes["platform"] not in _ALLOWED_PLATFORM:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="platform 只支持 android/harmony/ios"
        )
    script = await crud_app_script.update(db, script, changes)
    return ResponseModel(data=AppScriptOut.model_validate(script), message="用例已更新")


@router.delete(
    "/{script_id}",
    summary="删除用例",
    response_model=ResponseModel[dict],
)
async def delete_script(
    project_id: int,
    script_id: int,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:delete"))],
):
    script = await _ensure_script_in_project(
        db, project_id=project_id, script_id=script_id, user_id=current_user.id
    )
    await crud_app_script.remove(db, script)
    return success_response(data={"deleted": True}, message="用例已删除")


@router.post(
    "/batch-delete",
    summary="批量删除用例",
    response_model=ResponseModel[dict],
)
async def batch_delete_scripts(
    project_id: int,
    body: AppScriptBatchDelete,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:delete"))],
):
    """按 ID 批量删除（仅本项目；不存在/跨项目的 ID 计入 missing，不报错）。"""
    await require_project_access(db, project_id, current_user.id)
    deleted = 0
    missing: list[int] = []
    for script_id in dict.fromkeys(body.ids):
        script = await crud_app_script.get_in_project(db, project_id, script_id)
        if script is None:
            missing.append(script_id)
            continue
        await crud_app_script.remove(db, script)
        deleted += 1
    return success_response(
        data={"deleted": deleted, "missing": missing},
        message=f"已删除 {deleted} 条用例",
    )


@router.post(
    "/batch-category",
    summary="批量设置用例分类（人工归类）",
    response_model=ResponseModel[dict],
)
async def batch_set_category(
    project_id: int,
    body: AppScriptBatchCategory,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:edit"))],
):
    """把选中的用例统一归到某个分类；category 为空表示清除分类。"""
    await require_project_access(db, project_id, current_user.id)
    category = (body.category or "").strip() or None
    updated = 0
    missing: list[int] = []
    for script_id in dict.fromkeys(body.ids):
        script = await crud_app_script.get_in_project(db, project_id, script_id)
        if script is None:
            missing.append(script_id)
            continue
        await crud_app_script.update(db, script, {"category": category})
        updated += 1
    return success_response(
        data={"updated": updated, "missing": missing, "category": category},
        message=f"已归类 {updated} 条用例" if category else f"已清除 {updated} 条用例的分类",
    )


# ==================== 回放提交 ====================


@router.post(
    "/{script_id}/run",
    summary="回放用例（提交 run_app_script 任务，契约 §3.2）",
    response_model=ResponseModel[dict],
)
async def run_script(
    project_id: int,
    script_id: int,
    body: dict,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:execute"))],
):
    """提交回放：预创建 app_execution → 立 ai_task → 投递 app_tasks 队列。

    body: {device_udid, force?}。同用例活跃任务去重；投递失败立即标失败不留
    running 残骸。用例↔设备平台不匹配软拦截（force=true 跳过——语义步骤
    aiTap/aiInput 跨平台其实可回放，launch/runAdbShell 类步骤才必失败）。
    """
    from app.crud.ai.ai_task import crud_ai_task
    from app.crud.app_device.device import crud_app_device
    from app.tasks.ai_task import safe_dispatch

    device_udid = str((body or {}).get("device_udid") or "")
    if not device_udid:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="缺 device_udid")

    script = await _ensure_script_in_project(
        db, project_id=project_id, script_id=script_id, user_id=current_user.id
    )
    device = await crud_app_device.get_by_udid(db, device_udid)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="设备不存在")

    script_platform = script.platform or "android"
    device_platform = device.platform or "android"
    if script_platform != device_platform and not bool((body or {}).get("force")):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=(
                f"平台不匹配：用例为 {script_platform}，所选设备为 {device_platform}；"
                "确认要跨平台回放请带 force=true 重新提交"
            ),
        )

    # 去重按 (用例, 设备)：同一用例可在不同设备并行回放（单 Agent 多设备并行）
    existing = await crud_ai_task.find_active(
        db,
        project_id=project_id,
        task_type="run_app_script",
        biz_ref_id=script_id,
        device_udid=device_udid,
    )
    if existing:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"该用例在此设备上已有进行中的回放任务（task_id={existing.id}）",
        )

    # 先立账：预创建执行记录，前端立即可查
    execution = await crud_app_execution.create(
        db, script_id=script_id, device_udid=device_udid, status="pending"
    )
    task = await crud_ai_task.create(
        db,
        project_id=project_id,
        created_by=current_user.id,
        task_type="run_app_script",
        title=f"App 回放：{script.name}",
        input_params={
            "script_id": script_id,
            "execution_id": execution.id,
            "device_udid": device_udid,
            "platform": device_platform,  # 任务中心观战直播选解码器
            "script_name": script.name,
        },
        biz_ref_type="app_script",
        biz_ref_id=script_id,
    )
    await crud_app_execution.update(db, execution, {"ai_task_id": str(task.id)})

    async_result = safe_dispatch("run_app_script", task.id)
    if async_result is None:
        await crud_app_execution.update(db, execution, {"status": "failed"})
        await crud_ai_task.set_failed(
            db, task_id=task.id, error_message="任务投递失败（broker 不可用）"
        )
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="任务投递失败，请检查 Celery/Redis 服务",
        )
    return ResponseModel(
        data={"execution_id": execution.id, "task_id": task.id},
        message="回放任务已提交",
    )


# ==================== 执行记录（读侧，经 script 归属项目） ====================


@router.get("/{script_id}/executions", summary="用例的执行记录列表")
async def list_script_executions(
    project_id: int,
    script_id: int,
    db: Annotated[AsyncSession, Depends(deps.get_db)],
    current_user: Annotated[User, Depends(deps.require_permission("app_test:view"))],
    status_filter: Optional[str] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    await _ensure_script_in_project(
        db, project_id=project_id, script_id=script_id, user_id=current_user.id
    )
    rows, total = await crud_app_execution.get_list(
        db,
        project_id,
        script_id=script_id,
        status=status_filter,
        skip=(page - 1) * page_size,
        limit=page_size,
    )
    items = []
    for execution, script_name, script_platform, device_model, device_platform in rows:
        out = AppExecutionOut.model_validate(execution)
        out.script_name = script_name
        out.script_platform = script_platform
        out.device_name = device_model
        out.device_platform = device_platform
        items.append(out.model_dump(mode="json"))
    return page_response(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )
