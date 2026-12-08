import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  appDeviceApi,
  type ApkInstallJob,
  type ApkInstallStatus,
} from '@/api/appDevice'

const ACTIVE_STATUSES: ApkInstallStatus[] = ['queued', 'running']

/** APK 安装状态跨页面保留：组件卸载不取消上传，轮询在 store 内运行。 */
export const useApkInstallStore = defineStore('apkInstall', () => {
  const jobs = ref<ApkInstallJob[]>([])
  const uploading = ref(false)
  const uploadPercent = ref(0)
  const uploadFileName = ref('')
  const uploadUdid = ref('')
  const refreshing = ref(false)
  const lastError = ref('')

  let pollTimer: ReturnType<typeof setInterval> | null = null

  const activeJobs = computed(() =>
    jobs.value.filter((job) => ACTIVE_STATUSES.includes(job.status)),
  )
  const hasActiveJobs = computed(() => activeJobs.value.length > 0)

  function upsertJob(job: ApkInstallJob) {
    const index = jobs.value.findIndex((item) => item.id === job.id)
    if (index >= 0) jobs.value[index] = job
    else jobs.value.unshift(job)
    jobs.value = jobs.value.slice(0, 20)
  }

  async function refreshJobs() {
    if (refreshing.value) return
    refreshing.value = true
    try {
      const list = await appDeviceApi.listApkInstalls(20)
      jobs.value = list
      if (list.some((job) => ACTIVE_STATUSES.includes(job.status))) startPolling()
      else stopPolling()
    } catch {
      // 全局请求拦截器负责错误提示；轮询静默重试。
    } finally {
      refreshing.value = false
    }
  }

  async function install(file: File, udid: string) {
    uploading.value = true
    uploadPercent.value = 0
    uploadFileName.value = file.name
    uploadUdid.value = udid
    lastError.value = ''
    try {
      const job = await appDeviceApi.createApkInstall(udid, file, (percent) => {
        uploadPercent.value = percent
      })
      upsertJob(job)
      startPolling()
      return job
    } catch (error) {
      lastError.value = error instanceof Error ? error.message : 'APK 安装任务提交失败'
      throw error
    } finally {
      uploading.value = false
    }
  }

  function startPolling() {
    if (pollTimer) return
    pollTimer = setInterval(() => {
      void refreshJobs()
    }, 2000)
  }

  function stopPolling() {
    if (!pollTimer) return
    clearInterval(pollTimer)
    pollTimer = null
  }

  function clearUploadState() {
    uploadPercent.value = 0
    uploadFileName.value = ''
    uploadUdid.value = ''
    lastError.value = ''
  }

  return {
    jobs,
    uploading,
    uploadPercent,
    uploadFileName,
    uploadUdid,
    refreshing,
    lastError,
    activeJobs,
    hasActiveJobs,
    refreshJobs,
    install,
    startPolling,
    stopPolling,
    clearUploadState,
  }
})
