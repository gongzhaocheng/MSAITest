<template>
  <section class="apk-panel">
    <div class="apk-panel-head">
      <div class="apk-title">
        <span class="apk-title-icon"><i class="i-solar-cloud-upload-bold-duotone" /></span>
        <div>
          <div class="apk-title-main">APK 快捷安装</div>
          <div class="apk-title-sub">拖拽 APK 到下方区域，选择在线 Android 设备后安装</div>
        </div>
      </div>
      <el-button size="small" text :loading="store.refreshing" @click="store.refreshJobs()">
        <i class="i-solar-refresh-bold btn-icon" />刷新状态
      </el-button>
    </div>

    <div class="apk-panel-body">
      <div
        class="apk-drop-zone"
        :class="{ 'is-drag': dragActive, 'is-disabled': !androidDevices.length }"
        @click="chooseFile"
        @dragenter.prevent="dragActive = true"
        @dragover.prevent="dragActive = true"
        @dragleave.prevent="dragActive = false"
        @drop.prevent="handleDrop"
      >
        <input ref="fileInput" type="file" accept=".apk" class="apk-file-input" @change="handleFileChange" />
        <i class="i-solar-upload-track-bold-duotone drop-icon" />
        <div class="drop-main">{{ dragActive ? '松开即可选择 APK' : '将 APK 拖到此处，或点击选择文件' }}</div>
        <div class="drop-sub">仅支持 .apk，单文件最大 {{ MAX_MB }} MB</div>
      </div>

      <div class="apk-config">
        <div v-if="file" class="apk-file">
          <i class="i-solar-file-zip-bold file-icon" />
          <div class="file-meta">
            <div class="file-name" :title="file.name">{{ file.name }}</div>
            <div class="file-size">{{ formatBytes(file.size) }}</div>
          </div>
          <el-button text size="small" @click="clearFile">移除</el-button>
        </div>
        <div v-else class="apk-file is-empty">
          <i class="i-solar-file-zip-bold file-icon" />
          <span>尚未选择 APK</span>
        </div>

        <el-select
          v-model="selectedUdid"
          filterable
          placeholder="选择在线 Android 设备"
          class="apk-device-select"
          :disabled="!androidDevices.length"
        >
          <el-option
            v-for="device in androidDevices"
            :key="device.udid"
            :label="deviceLabel(device)"
            :value="device.udid"
          />
        </el-select>

        <el-button
          type="primary"
          :disabled="!file || !selectedUdid || store.uploading"
          :loading="store.uploading"
          @click="startInstall"
        >
          <i v-if="!store.uploading" class="i-solar-download-minimalistic-bold btn-icon" />
          {{ store.uploading ? '上传中…' : '安装到设备' }}
        </el-button>

        <el-progress
          v-if="store.uploading"
          :percentage="store.uploadPercent"
          :stroke-width="8"
          class="apk-progress"
        />
        <div v-if="!androidDevices.length" class="apk-empty-tip">
          暂无在线 Android 设备，请先启动 Agent 并连接设备
        </div>
      </div>
    </div>

    <div v-if="recentJobs.length" class="apk-jobs">
      <div class="apk-jobs-head">
        <span>最近安装</span>
        <span class="job-active" v-if="store.hasActiveJobs">{{ store.activeJobs.length }} 个任务进行中</span>
      </div>
      <div v-for="job in recentJobs" :key="job.id" class="apk-job">
        <i class="job-icon" :class="statusMeta(job).icon" />
        <div class="job-main">
          <div class="job-line">
            <span class="job-name" :title="job.file_name">{{ job.file_name }}</span>
            <el-tag :type="statusMeta(job).type" size="small" effect="light">{{ statusMeta(job).label }}</el-tag>
          </div>
          <div class="job-sub">
            {{ job.device_model || job.serial }} · {{ formatTime(job.created_at) }}
            <span v-if="job.message" class="job-message" :title="job.message">· {{ job.message }}</span>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import type { AppDevice, ApkInstallJob } from '@/api/appDevice'
import { useApkInstallStore } from '@/stores/apkInstall'

const props = defineProps<{
  devices: AppDevice[]
}>()

const MAX_MB = 500
const store = useApkInstallStore()
const fileInput = ref<HTMLInputElement | null>(null)
const file = ref<File | null>(null)
const selectedUdid = ref('')
const dragActive = ref(false)

const androidDevices = computed(() =>
  props.devices.filter((device) => (device.platform || 'android') === 'android' && device.online),
)
const recentJobs = computed(() => store.jobs.slice(0, 6))

function deviceLabel(device: AppDevice) {
  return `${device.model || device.serial}（${device.serial}）`
}

function chooseFile() {
  if (!androidDevices.value.length) {
    ElMessage.warning('暂无在线 Android 设备')
    return
  }
  fileInput.value?.click()
}

function validateAndSetFile(next: File | null) {
  if (!next) return
  if (!next.name.toLowerCase().endsWith('.apk')) {
    ElMessage.warning('仅支持 .apk 文件')
    return
  }
  if (next.size > MAX_MB * 1024 * 1024) {
    ElMessage.warning(`APK 不能超过 ${MAX_MB} MB`)
    return
  }
  file.value = next
}

function handleFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  validateAndSetFile(input.files?.[0] || null)
  input.value = ''
}

function handleDrop(event: DragEvent) {
  dragActive.value = false
  validateAndSetFile(event.dataTransfer?.files?.[0] || null)
}

function clearFile() {
  file.value = null
}

async function startInstall() {
  if (!file.value || !selectedUdid.value) return
  try {
    await store.install(file.value, selectedUdid.value)
    ElMessage.success('APK 安装任务已提交，切换页面不会丢失状态')
    file.value = null
    store.clearUploadState()
  } catch {
    // 请求拦截器已显示后端错误。
  }
}

function statusMeta(job: ApkInstallJob) {
  return {
    queued: { label: '排队中', type: 'info', icon: 'i-solar-clock-circle-bold' },
    running: { label: '安装中', type: 'warning', icon: 'i-solar-refresh-circle-bold job-spin' },
    success: { label: '安装成功', type: 'success', icon: 'i-solar-check-circle-bold' },
    failed: { label: '安装失败', type: 'danger', icon: 'i-solar-close-circle-bold' },
  }[job.status]
}

function formatBytes(bytes: number) {
  if (!bytes) return '0 B'
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function formatTime(value?: string) {
  if (!value) return '—'
  return value.replace('T', ' ').slice(0, 19)
}

watch(
  androidDevices,
  (devices) => {
    if (!devices.some((device) => device.udid === selectedUdid.value)) {
      selectedUdid.value = devices[0]?.udid || ''
    }
  },
  { immediate: true },
)

onMounted(() => {
  void store.refreshJobs()
})
</script>

<style scoped lang="scss">
.apk-panel {
  padding: 16px 18px;
  border: 1px solid var(--border-light);
  border-radius: 14px;
  background: var(--bg-card);
  box-shadow: var(--shadow-xs);
}

.apk-panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 14px;
}

.apk-title {
  display: flex;
  align-items: center;
  gap: 11px;
}

.apk-title-icon {
  display: inline-flex;
  width: 38px;
  height: 38px;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--brand-50);
  color: var(--brand-600);
  font-size: 22px;
}

.apk-title-main {
  font-size: var(--font-size-md);
  font-weight: var(--font-weight-semibold);
  color: var(--text-primary);
}

.apk-title-sub {
  margin-top: 2px;
  color: var(--text-secondary);
  font-size: var(--font-size-xs);
}

.apk-panel-body {
  display: grid;
  grid-template-columns: minmax(260px, 1.1fr) minmax(280px, 1fr);
  gap: 14px;
}

.apk-drop-zone {
  display: flex;
  min-height: 116px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  border: 1px dashed var(--brand-300);
  border-radius: 12px;
  background: linear-gradient(135deg, var(--brand-50), var(--bg-page));
  cursor: pointer;
  transition: var(--transition-fast);

  &:hover,
  &.is-drag {
    border-color: var(--brand-500);
    background: var(--brand-100);
    transform: translateY(-1px);
  }

  &.is-disabled {
    opacity: 0.6;
    cursor: not-allowed;
  }
}

.apk-file-input {
  display: none;
}

.drop-icon {
  color: var(--brand-600);
  font-size: 30px;
}

.drop-main {
  color: var(--text-primary);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
}

.drop-sub {
  color: var(--text-secondary);
  font-size: var(--font-size-xs);
}

.apk-config {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 9px;
}

.apk-file {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 9px;
  padding: 8px 10px;
  border: 1px solid var(--border-light);
  border-radius: 9px;
  background: var(--gray-50);

  &.is-empty {
    color: var(--text-placeholder);
  }
}

.file-icon {
  flex: none;
  color: var(--brand-600);
  font-size: 19px;
}

.file-meta {
  min-width: 0;
  flex: 1;
}

.file-name {
  overflow: hidden;
  color: var(--text-primary);
  font-size: var(--font-size-sm);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-size {
  color: var(--text-secondary);
  font-size: var(--font-size-xs);
}

.apk-device-select {
  width: 100%;
}

.apk-progress {
  margin-top: 2px;
}

.apk-empty-tip {
  color: var(--warning-600, #b45309);
  font-size: var(--font-size-xs);
}

.apk-jobs {
  margin-top: 15px;
  padding-top: 13px;
  border-top: 1px solid var(--border-light);
}

.apk-jobs-head {
  display: flex;
  justify-content: space-between;
  margin-bottom: 6px;
  color: var(--text-secondary);
  font-size: var(--font-size-xs);
  font-weight: var(--font-weight-semibold);
}

.job-active {
  color: var(--brand-600);
  font-weight: var(--font-weight-medium);
}

.apk-job {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 7px 8px;
  border-radius: 8px;

  &:hover {
    background: var(--bg-hover);
  }
}

.job-icon {
  margin-top: 2px;
  color: var(--brand-600);
  font-size: 17px;
}

.job-spin {
  animation: apk-spin 1s linear infinite;
}

.job-main {
  min-width: 0;
  flex: 1;
}

.job-line {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 8px;
}

.job-name {
  overflow: hidden;
  color: var(--text-primary);
  font-size: var(--font-size-sm);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.job-sub {
  overflow: hidden;
  margin-top: 2px;
  color: var(--text-secondary);
  font-size: var(--font-size-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.job-message {
  color: var(--text-placeholder);
}

@keyframes apk-spin {
  to { transform: rotate(360deg); }
}

@media (max-width: 900px) {
  .apk-panel-body {
    grid-template-columns: 1fr;
  }
}
</style>
