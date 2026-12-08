import quickStart from './chapters/quick-start.md?raw'
import modelConfiguration from './chapters/model-configuration.md?raw'
import projectConfiguration from './chapters/project-configuration.md?raw'
import functionTest from './chapters/function-test.md?raw'
import appTest from './chapters/app-test.md?raw'
import knowledgeBase from './chapters/knowledge-base.md?raw'
import reportsDefects from './chapters/reports-defects.md?raw'
import workerMonitoring from './chapters/worker-monitoring.md?raw'
import tools from './chapters/tools.md?raw'
import faq from './chapters/faq.md?raw'

export type ManualCategory = '入门指南' | '测试实践' | '运维与排障'

export interface ManualChapter {
  slug: string
  title: string
  category: ManualCategory
  summary: string
  keywords: string[]
  order: number
  applicableVersion: string
  updatedAt: string
  content: string
}

export const manualCategories: ManualCategory[] = ['入门指南', '测试实践', '运维与排障']

export const manualChapters: ManualChapter[] = [
  {
    slug: 'quick-start',
    title: '快速开始',
    category: '入门指南',
    summary: '了解平台模块、启动开源版、创建项目并跑通第一条测试流程。',
    keywords: ['快速开始', '启动', '安装', '登录', '项目', '工作流'],
    order: 1,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: quickStart,
  },
  {
    slug: 'model-configuration',
    title: '大模型配置',
    category: '入门指南',
    summary: '配置文本、视觉、嵌入和重排模型，理解模型家族与连接验证。',
    keywords: ['模型', '大模型', 'API Key', '视觉模型', '模型家族', '嵌入', '重排'],
    order: 2,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: modelConfiguration,
  },
  {
    slug: 'project-configuration',
    title: '项目配置',
    category: '入门指南',
    summary: '维护成员、模块、环境、数据库连接和项目级权限。',
    keywords: ['成员', '模块', '环境', '数据库', '权限', '项目配置'],
    order: 3,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: projectConfiguration,
  },
  {
    slug: 'function-test',
    title: '功能测试与 Excel 导入',
    category: '测试实践',
    summary: '管理需求与功能用例，掌握 Excel 导入、待评审状态和批量评审。',
    keywords: ['需求', '用例', 'Excel', '导入', '待评审', '评审', '导出'],
    order: 10,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: functionTest,
  },
  {
    slug: 'app-test',
    title: 'App 自动化与设备接入',
    category: '测试实践',
    summary: '从 AppGateway、Agent、ADB、APK 安装到操作台、智能导入、套件执行与排障。',
    keywords: ['App', '设备', 'Agent', 'Gateway', 'ADB', 'APK', '安装', '投屏', 'YAML', '套件', '智能导入'],
    order: 11,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: appTest,
  },
  {
    slug: 'knowledge-base',
    title: '项目知识库',
    category: '测试实践',
    summary: '上传和解析文档，使用知识检索、知识内容与知识图谱。',
    keywords: ['知识库', '文档', '检索', '知识图谱', '嵌入', '入库'],
    order: 12,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: knowledgeBase,
  },
  {
    slug: 'reports-defects',
    title: '报表与缺陷管理',
    category: '测试实践',
    summary: '查看测试资产、执行、缺陷和 AI 提效报表，形成质量闭环。',
    keywords: ['报表', '测试资产', '执行汇总', '缺陷', 'Bug', '质量'],
    order: 13,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: reportsDefects,
  },
  {
    slug: 'worker-monitoring',
    title: 'Worker 与任务监控',
    category: '运维与排障',
    summary: '理解 ai_tasks/app_tasks 队列，排查排队、Worker 离线和定时任务问题。',
    keywords: ['Worker', 'Celery', '队列', '排队', 'Redis', 'Beat', '定时任务'],
    order: 20,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: workerMonitoring,
  },
  {
    slug: 'tools',
    title: '常用工具',
    category: '运维与排障',
    summary: '使用 JSON 格式化、文本 Diff、编解码、时间戳和 Hash 工具。',
    keywords: ['JSON', 'Diff', '编解码', '时间戳', 'Hash', '工具'],
    order: 21,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: tools,
  },
  {
    slug: 'faq',
    title: '常见问题与故障排查',
    category: '运维与排障',
    summary: '按组件边界排查启动、模型、Excel、设备、任务队列和权限问题。',
    keywords: ['FAQ', '故障', '排障', '错误', '日志', '连接失败', '离线', '排队'],
    order: 22,
    applicableVersion: 'v2.4.0-open',
    updatedAt: '2026-12-08',
    content: faq,
  },
].sort((a, b) => a.order - b.order)

export function findManualChapter(slug?: string): ManualChapter | undefined {
  return manualChapters.find((chapter) => chapter.slug === slug)
}
