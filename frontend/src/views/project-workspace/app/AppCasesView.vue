<script setup lang="ts">
/**
 * App 自动化用例库（P2）
 *
 * 用例 = Midscene YAML（tasks 段）。列表 + 新建/编辑（CodeEditor 编 YAML）+ 回放
 * （选在线设备 → 提交 run_app_script 任务）+ 删除。录制沉淀走「智能操作台」，这里
 * 做管理与回放入口。
 */
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox, type UploadFile } from 'element-plus'
import { appTestApi, PLATFORM_LABEL, type AppScript } from '@/api/appTest'
import { appDeviceApi, type AppDevice } from '@/api/appDevice'
import AppPageHeader from '@/components/common/AppPageHeader.vue'
import AppSectionCard from '@/components/common/AppSectionCard.vue'
import AppEmpty from '@/components/common/AppEmpty.vue'
import AppStepEditor from './components/AppStepEditor.vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const projectId = computed(() => Number(route.params.id))

const canEdit = computed(() => userStore.hasPermission('app_test:edit'))
const canCreate = computed(() => userStore.hasPermission('app_test:create'))
const canDelete = computed(() => userStore.hasPermission('app_test:delete'))
const canExecute = computed(() => userStore.hasPermission('app_test:execute'))

const loading = ref(false)
const scripts = ref<AppScript[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const keyword = ref('')
/** 平台(系统)过滤:'' = 全部 */
const platformFilter = ref('')
/** 批量删除选中的用例 ID */
const selectedIds = ref<number[]>([])
/** 分类过滤 + 已有分类（筛选/编辑下拉用） */
const categoryFilter = ref('')
const categories = ref<string[]>([])

/** 人工归类弹窗（批量/单条共用） */
const categoryDialog = ref(false)
const categoryDraft = ref('')
const categoryTargets = ref<number[]>([])
const categorySaving = ref(false)

function openBatchCategory() {
  if (!selectedIds.value.length) return
  categoryTargets.value = [...selectedIds.value]
  categoryDraft.value = ''
  categoryDialog.value = true
}

function openCategory(s: AppScript) {
  categoryTargets.value = [s.id]
  categoryDraft.value = s.category || ''
  categoryDialog.value = true
}

async function saveCategory() {
  if (!categoryTargets.value.length || categorySaving.value) return
  categorySaving.value = true
  try {
    const res = (await appTestApi.batchSetCategory(
      projectId.value,
      categoryTargets.value,
      categoryDraft.value.trim() || null,
    )) as any
    const d = res?.data ?? {}
    ElMessage.success(
      categoryDraft.value.trim()
        ? `已归类 ${d.updated ?? 0} 条用例到「${categoryDraft.value.trim()}」`
        : `已清除 ${d.updated ?? 0} 条用例的分类`,
    )
    categoryDialog.value = false
    await Promise.all([load(), loadCategories()])
  } catch {
    /* 拦截器已提示 */
  } finally {
    categorySaving.value = false
  }
}

async function loadCategories() {
  try {
    categories.value = await appTestApi.listScriptCategories(projectId.value)
  } catch {
    categories.value = []
  }
}

function onSelectionChange(rows: AppScript[]) {
  selectedIds.value = rows.map((r) => r.id)
}

async function handleBatchDelete() {
  if (!selectedIds.value.length) return
  try {
    await ElMessageBox.confirm(
      `确定删除选中的 ${selectedIds.value.length} 条用例吗？删除后不可恢复。`,
      '批量删除',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    const res = (await appTestApi.batchDeleteScripts(projectId.value, selectedIds.value)) as any
    const d = res?.data ?? {}
    ElMessage.success(`已删除 ${d.deleted ?? 0} 条用例`)
    selectedIds.value = []
    await load()
void loadCategories()
  } catch {
    /* 拦截器已提示 */
  }
}

async function load() {
  loading.value = true
  try {
    const res = await appTestApi.listScripts(projectId.value, {
      keyword: keyword.value || undefined,
      platform: platformFilter.value || undefined,
      category: categoryFilter.value || undefined,
      page: page.value,
      page_size: pageSize.value,
    })
    scripts.value = res.items
    total.value = res.total
    selectedIds.value = []
  } catch {
    /* 拦截器已提示 */
  } finally {
    loading.value = false
  }
}
load()

const STATUS_META: Record<string, { label: string; type: string }> = {
  draft: { label: '草稿', type: 'info' },
  active: { label: '启用', type: 'success' },
  disabled: { label: '停用', type: 'warning' },
}

function stepCount(s: AppScript): number {
  return (s.yaml_content.match(/- ai[A-Z]/g) || []).length
}

// ==================== 新建 / 编辑 ====================
const editDialog = ref(false)
const editing = ref<AppScript | null>(null)
const form = ref({
  name: '',
  platform: 'android',
  target_app: '',
  category: '',
  status: 'active',
  yaml_content: '',
})
const saving = ref(false)

// ==================== 智能导入（Excel → LLM → YAML） ====================
const aiDialog = ref(false)
const aiFile = ref<File | null>(null)
const aiImporting = ref(false)
/** 选中 YAML 文件时直接导入（不调用大模型） */
const aiIsYaml = computed(() => /\.ya?ml$/i.test(aiFile.value?.name || ''))
const aiTargetApp = ref('')
const aiResult = ref<null | { created: number; degraded: number; failed: number; errors: string[] }>(null)

function resetAiImport() {
  aiFile.value = null
  aiResult.value = null
  aiImporting.value = false
}
function onAiFileChange(file: UploadFile) {
  aiFile.value = (file.raw as File) || null
  aiResult.value = null
}
function onAiFileRemove() {
  aiFile.value = null
}
async function startAiImport() {
  if (!aiFile.value || aiImporting.value) return
  aiImporting.value = true
  try {
    if (aiIsYaml.value) {
      const yamlRes = (await appTestApi.yamlImportScripts(projectId.value, aiFile.value)) as any
      const yd = yamlRes?.data ?? {}
      aiResult.value = {
        created: yd.created ?? 0,
        degraded: 0,
        failed: yd.failed ?? 0,
        errors: yd.errors ?? [],
      }
      ElMessage.success(`已导入 ${aiResult.value.created} 条 App 用例`)
      await load()
      return
    }
    const res = (await appTestApi.aiImportScripts(
      projectId.value,
      aiFile.value,
      aiTargetApp.value.trim() || undefined,
    )) as any
    const d = res?.data ?? {}
    aiResult.value = {
      created: d.created ?? 0,
      degraded: d.degraded ?? 0,
      failed: d.failed ?? 0,
      errors: d.errors ?? [],
    }
    ElMessage.success(`生成完成：新增 ${aiResult.value.created} 条 App 用例`)
    await load()
  } catch (e) {
    ElMessage.error(`生成失败：${(e as Error)?.message || '请稍后重试'}`)
  } finally {
    aiImporting.value = false
  }
}

const YAML_TEMPLATE = `tasks:
  - name: 示例任务
    flow:
      - aiTap: 定位描述（如 屏幕上的搜索按钮）
      - sleep: 800`

function openCreate() {
  editing.value = null
  form.value = {
    name: '',
    platform: 'android',
    target_app: '',
    category: '',
    status: 'active',
    yaml_content: YAML_TEMPLATE,
  }
  editDialog.value = true
}

function openEdit(s: AppScript) {
  editing.value = s
  form.value = {
    name: s.name,
    platform: s.platform || 'android',
    target_app: s.target_app || '',
    category: s.category || '',
    status: s.status,
    yaml_content: s.yaml_content,
  }
  editDialog.value = true
}

async function saveScript() {
  if (!form.value.name.trim()) {
    ElMessage.warning('请输入用例名称')
    return
  }
  if (!form.value.yaml_content.trim()) {
    ElMessage.warning('YAML 内容不能为空')
    return
  }
  saving.value = true
  try {
    const body = {
      name: form.value.name.trim(),
      platform: form.value.platform,
      target_app: form.value.target_app.trim() || undefined,
      category: form.value.category.trim() || null,
      status: form.value.status as AppScript['status'],
      yaml_content: form.value.yaml_content,
    }
    if (editing.value) {
      await appTestApi.updateScript(projectId.value, editing.value.id, body)
      ElMessage.success('用例已更新')
    } else {
      await appTestApi.createScript(projectId.value, body)
      ElMessage.success('用例已创建')
    }
    editDialog.value = false
    await Promise.all([load(), loadCategories()])
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = false
  }
}

async function handleDelete(s: AppScript) {
  try {
    await ElMessageBox.confirm(`确定删除用例「${s.name}」？`, '删除确认', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await appTestApi.deleteScript(projectId.value, s.id)
    ElMessage.success('已删除')
    await load()
  } catch (e) {
    if (e !== 'cancel') ElMessage.error('删除失败')
  }
}

// ==================== 回放 ====================
const runDialog = ref(false)
const runTarget = ref<AppScript | null>(null)
const runDevices = ref<AppDevice[]>([])
const runUdid = ref('')
const running = ref(false)

async function openRun(s: AppScript) {
  runTarget.value = s
  runUdid.value = ''
  runDialog.value = true
  try {
    const list = await appDeviceApi.listDevices()
    runDevices.value = list.filter((d) => d.online)
  } catch {
    runDevices.value = []
  }
}

/** 所选设备与用例平台不一致（软警告：语义步骤可跨平台，launch/shell 步骤必失败） */
const runMismatch = computed(() => {
  const device = runDevices.value.find((d) => d.udid === runUdid.value)
  if (!runTarget.value || !device) return false
  return (device.platform || 'android') !== (runTarget.value.platform || 'android')
})

async function confirmRun() {
  if (!runTarget.value || !runUdid.value) {
    ElMessage.warning('请选择一台在线设备')
    return
  }
  if (runMismatch.value) {
    try {
      await ElMessageBox.confirm(
        `用例是${PLATFORM_LABEL[runTarget.value.platform] || runTarget.value.platform}平台的，` +
          '所选设备平台不一致——launch/系统 shell 类步骤会失败，纯语义步骤（aiTap 等）可以跨平台。确定仍要回放？',
        '平台不匹配',
        { type: 'warning', confirmButtonText: '仍要回放', cancelButtonText: '取消' },
      )
    } catch {
      return
    }
  }
  running.value = true
  try {
    const res = await appTestApi.runScript(
      projectId.value,
      runTarget.value.id,
      runUdid.value,
      runMismatch.value,
    )
    ElMessage.success('回放任务已提交')
    runDialog.value = false
    // 直达 AI 任务详情页:观战直播 + 阶段/日志/产出一页全有(替代旧的执行记录页实时弹框)
    router.push({
      name: 'AiTaskDetail',
      params: { id: projectId.value, taskId: res.task_id },
    })
  } catch {
    /* 拦截器已提示 */
  } finally {
    running.value = false
  }
}
</script>

<template>
  <div class="cases-page">
    <AppPageHeader
      icon="i-app-test-case"
      title="App 自动化用例"
      description="管理录制沉淀的用例（Midscene YAML），选设备一键回放"
      :breadcrumbs="['App 自动化', '测试用例']"
    >
      <template #actions>
        <el-button @click="router.push({ name: 'AppConsole', params: { id: projectId } })">
          <i class="i-solar-cpu-bolt-bold btn-icon" />去操作台录制
        </el-button>
        <el-button v-if="canCreate" @click="aiDialog = true">
          <i class="i-solar-magic-stick-3-bold btn-icon" />智能导入
        </el-button>
        <el-button v-if="canCreate" type="primary" @click="openCreate">
          <i class="i-solar-add-circle-bold btn-icon" />新建用例
        </el-button>
      </template>
    </AppPageHeader>

    <div class="toolbar">
      <el-input
        v-model="keyword"
        placeholder="搜索用例名 / 目标应用"
        clearable
        class="tb-search"
        @keyup.enter="((page = 1), load())"
        @clear="((page = 1), load())"
      >
        <template #prefix><i class="i-solar-magnifer-linear" /></template>
      </el-input>
      <el-select
        v-model="platformFilter"
        class="tb-platform"
        placeholder="全部系统"
        clearable
        @change="((page = 1), load())"
      >
        <el-option label="安卓" value="android" />
        <el-option label="鸿蒙" value="harmony" />
        <el-option label="iOS" value="ios" />
      </el-select>
      <el-select
        v-model="categoryFilter"
        class="tb-platform"
        placeholder="全部分类"
        clearable
        filterable
        @change="((page = 1), load())"
      >
        <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
      </el-select>
      <el-button @click="((page = 1), load())">查询</el-button>
      <el-button
        v-if="canEdit"
        type="primary"
        plain
        :disabled="!selectedIds.length"
        @click="openBatchCategory"
      >
        <i class="i-solar-tag-bold btn-icon-sm" />设置分类
        <span v-if="selectedIds.length">（{{ selectedIds.length }}）</span>
      </el-button>
      <el-button
        v-if="canDelete"
        type="danger"
        plain
        :disabled="!selectedIds.length"
        @click="handleBatchDelete"
      >
        <i class="i-solar-trash-bin-trash-linear btn-icon-sm" />批量删除
        <span v-if="selectedIds.length">（{{ selectedIds.length }}）</span>
      </el-button>
    </div>

    <AppSectionCard>
      <el-table
        v-loading="loading"
        :data="scripts"
        class="cases-table"
        row-key="id"
        @selection-change="onSelectionChange"
      >
        <el-table-column v-if="canDelete" type="selection" width="46" />
        <el-table-column label="用例名称" min-width="220">
          <template #default="{ row }">
            <div class="cell-name">
              <i class="i-app-mobile cell-icon" />
              <div>
                <div class="name-main">
                  {{ row.name }}
                  <span class="platform-chip" :class="`is-${row.platform || 'android'}`">
                    {{ PLATFORM_LABEL[row.platform] || row.platform || '安卓' }}
                  </span>
                  <span v-if="row.category" class="category-chip">{{ row.category }}</span>
                </div>
                <div v-if="row.target_app" class="name-sub">{{ row.target_app }}</div>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="步骤" width="80" align="center">
          <template #default="{ row }">
            <span class="step-badge">{{ stepCount(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="STATUS_META[row.status]?.type || 'info'" size="small" effect="light">
              {{ STATUS_META[row.status]?.label || row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">
            <span class="muted">{{ row.updated_at?.replace('T', ' ').slice(0, 19) || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="320" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="canExecute"
              type="primary"
              size="small"
              text
              @click="openRun(row)"
            >
              <i class="i-solar-play-circle-bold btn-icon-sm" />回放
            </el-button>
            <el-button size="small" text @click="openEdit(row)">
              <i class="i-solar-pen-linear btn-icon-sm" />{{ canEdit ? '编辑' : '查看' }}
            </el-button>
            <el-button v-if="canEdit" size="small" text @click="openCategory(row)">
              <i class="i-solar-tag-bold btn-icon-sm" />归类
            </el-button>
            <el-button v-if="canDelete" type="danger" size="small" text @click="handleDelete(row)">
              删除
            </el-button>
          </template>
        </el-table-column>
        <template #empty>
          <AppEmpty
            v-if="!loading"
            scene="data"
            description="还没有用例。去「智能操作台」用自然语言录一条，或手动新建。"
          />
        </template>
      </el-table>

      <div v-if="total > pageSize" class="pager">
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="total, prev, pager, next"
          background
          @current-change="load"
        />
      </div>
    </AppSectionCard>

    <!-- 新建 / 编辑 -->
    <el-dialog v-model="editDialog" :title="editing ? '编辑用例' : '新建用例'" width="900px" top="6vh">
      <div class="edit-form">
        <div class="ef-row">
          <el-input v-model="form.name" placeholder="用例名称" maxlength="128" class="ef-name" />
          <el-select v-model="form.platform" class="ef-platform">
            <el-option label="安卓" value="android" />
            <el-option label="鸿蒙" value="harmony" />
            <el-option label="iOS" value="ios" />
          </el-select>
          <el-input v-model="form.target_app" placeholder="目标应用（可选）" class="ef-app" />
          <el-select
            v-model="form.category"
            class="ef-category"
            placeholder="分类（可选）"
            clearable
            filterable
            allow-create
            default-first-option
          >
            <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
          </el-select>
          <el-select v-model="form.status" class="ef-status">
            <el-option label="启用" value="active" />
            <el-option label="草稿" value="draft" />
            <el-option label="停用" value="disabled" />
          </el-select>
        </div>
        <div class="ef-label">用例步骤</div>
        <AppStepEditor v-model="form.yaml_content" :readonly="!canEdit" :platform="form.platform" />
      </div>
      <template #footer>
        <el-button @click="editDialog = false">取消</el-button>
        <el-button v-if="canEdit" type="primary" :loading="saving" @click="saveScript">保存</el-button>
      </template>
    </el-dialog>

    <!-- 人工归类（批量/单条） -->
    <el-dialog v-model="categoryDialog" title="设置分类" width="420px">
      <p class="run-tip">
        将为选中的 <b>{{ categoryTargets.length }}</b> 条用例设置分类；留空表示清除分类。
      </p>
      <el-select
        v-model="categoryDraft"
        style="width: 100%"
        placeholder="选择或输入新分类"
        clearable
        filterable
        allow-create
        default-first-option
      >
        <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
      </el-select>
      <template #footer>
        <el-button @click="categoryDialog = false">取消</el-button>
        <el-button type="primary" :loading="categorySaving" @click="saveCategory">确定</el-button>
      </template>
    </el-dialog>

    <!-- 回放选设备 -->
    <el-dialog v-model="runDialog" title="回放用例" width="440px">
      <div class="run-body">
        <p class="run-tip">
          用例「<b>{{ runTarget?.name }}</b>」将在所选设备上回放，执行过程可在「执行记录」查看。
        </p>
        <el-select v-model="runUdid" placeholder="选择在线设备" filterable style="width: 100%">
          <el-option
            v-for="d in runDevices"
            :key="d.udid"
            :label="`${PLATFORM_LABEL[d.platform || 'android']} · ${d.model || d.serial}（${d.udid}）`"
            :value="d.udid"
          />
        </el-select>
        <el-alert
          v-if="runMismatch"
          type="warning"
          :closable="false"
          show-icon
          title="所选设备与用例平台不一致，launch/系统 shell 类步骤会失败"
        />
        <el-empty v-if="!runDevices.length" description="暂无在线设备" :image-size="60" />
      </div>
      <template #footer>
        <el-button @click="runDialog = false">取消</el-button>
        <el-button type="primary" :loading="running" :disabled="!runUdid" @click="confirmRun">
          开始回放
        </el-button>
      </template>
    </el-dialog>

    <!-- 智能导入：Excel → LLM 生成 Midscene YAML -->
    <el-dialog
      v-model="aiDialog"
      title="智能导入 App 用例"
      width="620px"
      :close-on-click-modal="false"
      @closed="resetAiImport"
    >
      <el-upload
        drag
        :auto-upload="false"
        :limit="1"
        accept=".xlsx,.xlsm,.yaml,.yml"
        :on-change="onAiFileChange"
        :on-remove="onAiFileRemove"
      >
        <i class="i-solar-magic-stick-3-bold ai-upload-icon" />
        <div class="el-upload__text">将 Excel / YAML 拖到此处，或 <em>点击选择文件</em></div>
      </el-upload>
      <div class="ai-tip">
        <template v-if="aiIsYaml">
          直接导入 Midscene YAML（不调用大模型）：文件内每个 task 生成一条用例，动作按 YAML 原样保存；
          需 UTF-8 编码、≤2MB。
        </template>
        <template v-else>
          读取「用例编号 / 模块 / 测试内容」列，逐条调用大模型生成 Midscene YAML（弹窗类操作自动写成条件式）。
          单次最多 60 条，生成约需 1-3 分钟；结构不合规的行会降级为单 aiAct 用例。
        </template>
      </div>
      <el-form label-width="110px" style="margin-top: 12px">
        <el-form-item v-if="!aiIsYaml" label="目标应用包名">
          <el-input
            v-model="aiTargetApp"
            placeholder="如 com.ea.simcitymobile.huawei（生成 launch 步骤用）"
            clearable
          />
        </el-form-item>
      </el-form>
      <div v-if="aiResult" class="ai-result">
        <p>
          {{ aiIsYaml ? '导入完成' : '生成完成' }}：新增 <b>{{ aiResult.created }}</b> 条
          <template v-if="!aiIsYaml">
            ，降级模板 <b>{{ aiResult.degraded }}</b> 条
          </template>
          ，失败 <b>{{ aiResult.failed }}</b> 条
        </p>
        <div v-if="aiResult.errors.length" class="ai-errors">
          <p v-for="(e, i) in aiResult.errors" :key="i">{{ e }}</p>
        </div>
      </div>
      <template #footer>
        <el-button @click="aiDialog = false">取消</el-button>
        <el-button type="primary" :loading="aiImporting" :disabled="!aiFile" @click="startAiImport">
          {{ aiIsYaml ? (aiImporting ? '导入中…' : '导入 YAML') : (aiImporting ? '生成中（1-3分钟）' : '开始生成') }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
.cases-page {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.btn-icon { margin-right: 4px; }
.btn-icon-sm { margin-right: 3px; }
.toolbar {
  display: flex;
  gap: 12px;
  .tb-search { max-width: 320px; }
  .tb-platform { width: 132px; flex-shrink: 0; }
}
.cell-name {
  display: flex;
  align-items: center;
  gap: 10px;
  .cell-icon { font-size: 20px; color: var(--brand-500); }
  .name-main { font-weight: var(--font-weight-medium); color: var(--text-primary); }
  .name-sub { font-size: var(--font-size-xs); color: var(--text-secondary); }
}
.platform-chip {
  display: inline-block;
  margin-left: 6px;
  padding: 0 6px;
  border-radius: var(--radius-full);
  font-size: 11px;
  font-weight: var(--font-weight-medium);
  line-height: 18px;
  vertical-align: 1px;
  &.is-android { background: var(--brand-50); color: var(--brand-600); }
  &.is-harmony { background: var(--color-info-50); color: var(--color-info-600); }
  &.is-ios { background: var(--gray-100); color: var(--gray-700); }
}
.step-badge {
  display: inline-flex;
  min-width: 24px;
  height: 20px;
  padding: 0 6px;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-full);
  background: var(--brand-50);
  color: var(--brand-600);
  font-size: 11px;
  font-weight: var(--font-weight-semibold);
}
.muted { color: var(--text-placeholder); font-size: var(--font-size-sm); }
.pager { display: flex; justify-content: flex-end; margin-top: 12px; }

.edit-form { display: flex; flex-direction: column; gap: 12px; }
.ef-row { display: flex; gap: 10px; }
.ef-name { flex: 1; }
.ef-platform { width: 100px; }
.ef-app { width: 180px; }
.ef-status { width: 110px; }
.ef-category { width: 150px; }
.category-chip {
  display: inline-block;
  margin-left: 6px;
  padding: 0 6px;
  border-radius: var(--radius-full);
  font-size: 11px;
  line-height: 18px;
  vertical-align: 1px;
  color: var(--text-secondary);
  background: var(--bg-hover);
  border: 1px solid var(--border-light);
}
.ef-label {
  font-size: var(--font-size-sm);
  color: var(--text-secondary);
  font-weight: var(--font-weight-medium);
}
.run-body { display: flex; flex-direction: column; gap: 12px; }
.run-tip { font-size: var(--font-size-sm); color: var(--text-regular); margin: 0; line-height: 1.6; }

/* 智能导入 */
.ai-upload-icon { font-size: 40px; color: var(--brand-500); margin-bottom: 8px; }
.ai-tip { margin-top: 8px; font-size: var(--font-size-xs); color: var(--text-secondary); line-height: 1.6; }
.ai-result {
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  background: var(--brand-50);
  font-size: var(--font-size-sm);
  b { color: var(--brand-700); }
}
.ai-errors { margin-top: 6px; font-size: var(--font-size-xs); color: var(--text-secondary); p { margin: 2px 0; } }
</style>
