<template>
  <div class="manual-page">
    <header class="manual-header">
      <div>
        <div class="manual-eyebrow">HONEYCOMB AITEST HANDBOOK</div>
        <h1>使用文档</h1>
        <p>查找功能说明、操作步骤和故障排查方法</p>
      </div>
      <button v-if="fromPath" class="return-button" type="button" @click="returnToOrigin">
        <i class="i-solar-alt-arrow-left-linear" />
        返回原页面
      </button>
    </header>

    <div class="manual-shell">
      <aside class="manual-sidebar">
        <label class="manual-search">
          <i class="i-solar-magnifer-linear" />
          <input v-model.trim="searchQuery" type="search" placeholder="搜索手册内容" />
          <button v-if="searchQuery" type="button" title="清空" @click="searchQuery = ''">
            <i class="i-solar-close-circle-linear" />
          </button>
        </label>

        <div v-if="searchQuery" class="search-results">
          <div class="side-caption">找到 {{ searchResults.length }} 条结果</div>
          <button
            v-for="result in searchResults"
            :key="`${result.chapter.slug}-${result.anchor || 'top'}`"
            type="button"
            class="search-result"
            @click="navigate(result.chapter.slug, result.anchor)"
          >
            <small>{{ result.chapter.category }}</small>
            <strong>{{ result.chapter.title }}</strong>
            <span>{{ result.excerpt }}</span>
          </button>
          <div v-if="!searchResults.length" class="side-empty">
            没有匹配内容，试试“用例”“设备”“Worker”或“Excel”。
          </div>
        </div>

        <nav v-else aria-label="手册章节">
          <section v-for="group in groupedChapters" :key="group.category" class="chapter-group">
            <div class="side-caption">{{ group.category }}</div>
            <button
              v-for="chapter in group.chapters"
              :key="chapter.slug"
              type="button"
              class="chapter-link"
              :class="{ active: chapter.slug === currentChapter?.slug }"
              @click="navigate(chapter.slug)"
            >
              <i class="i-solar-document-text-linear" />
              <span>{{ chapter.title }}</span>
            </button>
          </section>
        </nav>
      </aside>

      <main v-if="currentChapter" class="manual-article">
        <nav class="manual-breadcrumb" aria-label="面包屑">
          <button type="button" @click="navigate(firstChapter?.slug)">使用文档</button>
          <i class="i-solar-alt-arrow-right-linear" />
          <span>{{ currentChapter.category }}</span>
          <i class="i-solar-alt-arrow-right-linear" />
          <strong>{{ currentChapter.title }}</strong>
        </nav>

        <div class="article-meta">
          <span>{{ currentChapter.category }}</span>
          <span>{{ currentChapter.applicableVersion }}</span>
          <span>更新于 {{ currentChapter.updatedAt }}</span>
          <button type="button" @click="copyCurrentLink">
            <i class="i-solar-link-linear" />
            复制链接
          </button>
        </div>

        <p class="article-summary">{{ currentChapter.summary }}</p>

        <article
          ref="articleEl"
          class="markdown-body"
          @click="handleArticleClick"
          v-html="articleHtml"
        />

        <footer class="article-pagination">
          <button v-if="previousChapter" type="button" @click="navigate(previousChapter.slug)">
            <i class="i-solar-alt-arrow-left-linear" />
            <span>
              <small>上一篇</small>
              {{ previousChapter.title }}
            </span>
          </button>
          <span v-else />
          <button
            v-if="nextChapter"
            type="button"
            class="next"
            @click="navigate(nextChapter.slug)"
          >
            <span>
              <small>下一篇</small>
              {{ nextChapter.title }}
            </span>
            <i class="i-solar-alt-arrow-right-linear" />
          </button>
        </footer>
      </main>

      <aside v-if="currentChapter && outline.length" class="manual-outline">
        <div class="side-caption">本页目录</div>
        <button
          v-for="item in outline"
          :key="item.id"
          type="button"
          :class="{ sub: item.level === 3, active: item.id === activeHeadingId }"
          @click="scrollToHeading(item.id)"
        >
          {{ item.title }}
        </button>
      </aside>

      <div v-if="!currentChapter" class="manual-not-found">
        <i class="i-solar-file-corrupted-bold-duotone" />
        <h2>没有找到这个章节</h2>
        <p>文档地址可能已经调整，请返回手册首页。</p>
        <el-button type="primary" @click="navigate(firstChapter?.slug)">返回手册首页</el-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useMarkdown } from '@/composables/useMarkdown'
import {
  findManualChapter,
  manualCategories,
  manualChapters,
  type ManualChapter,
} from '@/docs/manual'

interface OutlineItem {
  id: string
  title: string
  level: number
  start: number
}

interface SearchResult {
  chapter: ManualChapter
  anchor?: string
  excerpt: string
  score: number
}

const route = useRoute()
const router = useRouter()
const { render: renderMarkdown } = useMarkdown()

const articleEl = ref<HTMLElement | null>(null)
const searchQuery = ref('')
const activeHeadingId = ref('')
let scrollContainer: HTMLElement | null = null
let scrollFrame = 0

const firstChapter = computed(() => manualChapters[0])
const currentChapter = computed(() => {
  const slug = String(route.params.chapterSlug || firstChapter.value?.slug || '')
  return findManualChapter(slug)
})

const fromPath = computed(() => {
  const from = route.query.from
  return typeof from === 'string' && from.startsWith('/') && !from.startsWith('//') ? from : ''
})

const groupedChapters = computed(() =>
  manualCategories
    .map((category) => ({
      category,
      chapters: manualChapters.filter((chapter) => chapter.category === category),
    }))
    .filter((group) => group.chapters.length),
)

function slugifyHeading(title: string, index: number): string {
  return (
    title
      .toLocaleLowerCase()
      .replace(/<[^>]+>/g, '')
      .replace(/[^\p{Letter}\p{Number}]+/gu, '-')
      .replace(/^-|-$/g, '') || `section-${index + 1}`
  )
}

function parseOutline(chapter: ManualChapter): OutlineItem[] {
  const used = new Map<string, number>()
  return [...chapter.content.matchAll(/^(#{2,3})\s+(.+)$/gm)].map((match, index) => {
    const base = slugifyHeading(match[2].trim(), index)
    const count = used.get(base) || 0
    used.set(base, count + 1)
    return {
      id: count ? `${base}-${count + 1}` : base,
      title: match[2].replace(/[`*_]/g, '').trim(),
      level: match[1].length,
      start: match.index ?? 0,
    }
  })
}

const outline = computed(() => (currentChapter.value ? parseOutline(currentChapter.value) : []))

const articleHtml = computed(() => {
  if (!currentChapter.value) return ''
  let index = 0
  const content = currentChapter.value.content.replace(/^\uFEFF/, '')
  return renderMarkdown(content).replace(/<h([23])>/g, (match, level) => {
    const heading = outline.value[index++]
    return heading ? `<h${level} id="${heading.id}">` : match
  })
})

const chapterIndex = computed(() =>
  manualChapters.findIndex((chapter) => chapter.slug === currentChapter.value?.slug),
)
const previousChapter = computed(() =>
  chapterIndex.value > 0 ? manualChapters[chapterIndex.value - 1] : undefined,
)
const nextChapter = computed(() =>
  chapterIndex.value >= 0 ? manualChapters[chapterIndex.value + 1] : undefined,
)

function plainText(value: string): string {
  return value
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/[`#>*_|\[\]()-]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function findAnchor(chapter: ManualChapter, query: string): string | undefined {
  const needle = query.toLocaleLowerCase()
  const items = parseOutline(chapter)
  const titleHit = items.find((item) => item.title.toLocaleLowerCase().includes(needle))
  if (titleHit) return titleHit.id
  const contentIndex = chapter.content.toLocaleLowerCase().indexOf(needle)
  if (contentIndex < 0) return undefined
  return [...items].reverse().find((item) => item.start <= contentIndex)?.id
}

const searchResults = computed<SearchResult[]>(() => {
  const query = searchQuery.value.toLocaleLowerCase()
  if (!query) return []
  return manualChapters
    .map((chapter) => {
      const content = plainText(chapter.content)
      const haystack = `${chapter.title} ${chapter.summary} ${chapter.keywords.join(' ')} ${content}`.toLocaleLowerCase()
      const firstHit = haystack.indexOf(query)
      if (firstHit < 0) return undefined
      const titleScore = chapter.title.toLocaleLowerCase().includes(query) ? 100 : 0
      const keywordScore = chapter.keywords.some((keyword) =>
        keyword.toLocaleLowerCase().includes(query),
      )
        ? 50
        : 0
      const contentHit = content.toLocaleLowerCase().indexOf(query)
      const start = Math.max(0, contentHit - 35)
      return {
        chapter,
        anchor: findAnchor(chapter, query),
        excerpt:
          contentHit >= 0
            ? `${start > 0 ? '…' : ''}${content.slice(start, start + 90)}${
                content.length > start + 90 ? '…' : ''
              }`
            : chapter.summary,
        score: titleScore + keywordScore + Math.max(1, 30 - firstHit / 100),
      }
    })
    .filter((item): item is SearchResult => Boolean(item))
    .sort((a, b) => b.score - a.score)
    .slice(0, 12)
})

function navigate(slug?: string, anchor?: string) {
  if (!slug) return
  searchQuery.value = ''
  const query = fromPath.value ? { from: fromPath.value } : undefined
  if (slug === firstChapter.value?.slug && !anchor) {
    router.push({ name: 'UserManual', query })
    return
  }
  router.push({
    name: 'UserManualChapter',
    params: { chapterSlug: slug },
    query,
    hash: anchor ? `#${anchor}` : '',
  })
}

function returnToOrigin() {
  if (fromPath.value) router.push(fromPath.value)
}

async function scrollToHeading(id: string) {
  await nextTick()
  articleEl.value?.querySelector<HTMLElement>(`#${CSS.escape(id)}`)?.scrollIntoView({
    behavior: 'smooth',
    block: 'start',
  })
}

async function scrollToHashOrTop() {
  await nextTick()
  if (route.hash) {
    await scrollToHeading(decodeURIComponent(route.hash.slice(1)))
  } else if (scrollContainer) {
    scrollContainer.scrollTo({ top: 0, behavior: 'smooth' })
  }
  syncActiveHeading()
}

function syncActiveHeading() {
  if (!articleEl.value || !outline.value.length) return
  const containerTop = scrollContainer?.getBoundingClientRect().top || 0
  let current = outline.value[0]?.id || ''
  for (const item of outline.value) {
    const heading = articleEl.value.querySelector<HTMLElement>(`#${CSS.escape(item.id)}`)
    if (heading && heading.getBoundingClientRect().top - containerTop <= 110) {
      current = item.id
    } else {
      break
    }
  }
  activeHeadingId.value = current
}

function requestActiveHeadingSync() {
  cancelAnimationFrame(scrollFrame)
  scrollFrame = requestAnimationFrame(syncActiveHeading)
}

function handleArticleClick(event: MouseEvent) {
  const anchor = (event.target as HTMLElement | null)?.closest<HTMLAnchorElement>('a[href]')
  if (!anchor) return
  const url = new URL(anchor.href, window.location.href)
  if (url.origin !== window.location.origin) return

  if (url.pathname.startsWith('/workspace/manual/')) {
    event.preventDefault()
    router.push(`${url.pathname}${url.search}${url.hash}`)
    return
  }

  if (url.hash && `${url.pathname}` === route.path) {
    event.preventDefault()
    scrollToHeading(decodeURIComponent(url.hash.slice(1)))
  }
}

async function copyCurrentLink() {
  try {
    await navigator.clipboard.writeText(window.location.href)
    ElMessage.success('章节链接已复制')
  } catch {
    ElMessage.warning('复制失败，请从浏览器地址栏复制')
  }
}

onMounted(() => {
  scrollContainer = document.querySelector<HTMLElement>('.ws-main')
  scrollContainer?.addEventListener('scroll', requestActiveHeadingSync, { passive: true })
  scrollToHashOrTop()
})

onBeforeUnmount(() => {
  scrollContainer?.removeEventListener('scroll', requestActiveHeadingSync)
  cancelAnimationFrame(scrollFrame)
})

watch(
  () => [route.params.chapterSlug, route.hash],
  () => scrollToHashOrTop(),
)
</script>

<style scoped lang="scss">
.manual-page {
  min-width: 0;
  min-height: 100%;
  padding: 24px 18px 40px;
  color: var(--text-primary);
  overflow-wrap: anywhere;
}

.manual-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin: 0 0 20px;

  h1 {
    margin: 4px 0;
    font-size: 28px;
    line-height: 1.25;
  }

  p {
    margin: 0;
    color: var(--text-secondary);
  }
}

.manual-eyebrow {
  color: var(--brand-600);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 1.6px;
}

.return-button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border: 1px solid var(--border-base);
  border-radius: 8px;
  background: var(--bg-card);
  color: var(--text-regular);
  cursor: pointer;
  transition: var(--transition-fast);

  &:hover {
    color: var(--brand-600);
    border-color: var(--brand-300);
  }
}

.manual-shell {
  display: grid;
  grid-template-columns: 230px minmax(0, 1fr) 190px;
  align-items: start;
  gap: 12px;
  width: 100%;
}

.manual-sidebar,
.manual-outline,
.manual-article,
.manual-not-found {
  border: 1px solid var(--border-light);
  border-radius: 14px;
  background: var(--bg-card);
  box-shadow: var(--shadow-xs);
}

.manual-sidebar,
.manual-outline {
  position: sticky;
  top: 18px;
  max-height: calc(100vh - 110px);
  overflow-y: auto;
}

.manual-sidebar {
  padding: 14px;
}

.manual-outline {
  padding: 16px 12px;
}

.manual-search {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 38px;
  padding: 0 10px;
  border: 1px solid var(--border-base);
  border-radius: 9px;
  color: var(--text-placeholder);

  &:focus-within {
    border-color: var(--brand-400);
    box-shadow: 0 0 0 3px var(--brand-glow-soft);
  }

  input {
    min-width: 0;
    width: 100%;
    border: 0;
    outline: 0;
    background: transparent;
    color: var(--text-primary);
  }

  button {
    padding: 2px;
    border: 0;
    background: none;
    color: inherit;
    cursor: pointer;
  }
}

.chapter-group {
  margin-top: 18px;
}

.side-caption {
  padding: 0 8px 7px;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 600;
}

.chapter-link,
.search-result,
.manual-outline button {
  width: 100%;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text-regular);
  text-align: left;
  cursor: pointer;
  transition: var(--transition-fast);

  &:hover {
    background: var(--bg-hover);
    color: var(--text-primary);
  }
}

.chapter-link {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 2px 0;
  padding: 9px 10px;

  &.active {
    background: var(--brand-50);
    color: var(--brand-700);
    font-weight: 600;
  }
}

.search-results {
  margin-top: 16px;
}

.search-result {
  display: block;
  margin-bottom: 4px;
  padding: 10px;

  small,
  strong,
  span {
    display: block;
  }

  small {
    margin-bottom: 3px;
    color: var(--brand-600);
    font-size: 11px;
  }

  span {
    margin-top: 4px;
    color: var(--text-secondary);
    font-size: 12px;
    line-height: 1.5;
  }
}

.side-empty {
  padding: 18px 10px;
  color: var(--text-secondary);
  font-size: 13px;
  line-height: 1.6;
}

.manual-article {
  min-height: 720px;
  padding: 28px 24px;
}

.manual-breadcrumb {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 17px;
  color: var(--text-secondary);
  font-size: 12px;

  button {
    padding: 2px 3px;
    border: 0;
    background: transparent;
    color: var(--brand-600);
    cursor: pointer;
  }

  strong {
    overflow: hidden;
    color: var(--text-regular);
    font-weight: 500;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  i {
    flex: none;
    color: var(--text-placeholder);
  }
}

.article-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  color: var(--text-secondary);
  font-size: 12px;

  span:not(:last-of-type)::after {
    margin-left: 10px;
    content: '·';
  }

  button {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    margin-left: auto;
    padding: 5px 9px;
    border: 1px solid var(--border-base);
    border-radius: 8px;
    background: var(--bg-card);
    color: var(--text-regular);
    font-size: 12px;
    cursor: pointer;

    &:hover {
      color: var(--brand-600);
      border-color: var(--brand-300);
    }
  }
}

.article-summary {
  margin: 14px 0 30px;
  padding: 13px 16px;
  border-radius: 9px;
  background: var(--brand-50);
  color: var(--brand-800);
}

.markdown-body {
  color: var(--text-regular);
  font-size: 15px;
  line-height: 1.8;

  :deep(h1) {
    margin: 0 0 24px;
    color: var(--text-primary);
    font-size: 30px;
    line-height: 1.3;
  }

  :deep(h2) {
    margin: 38px 0 12px;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--border-light);
    color: var(--text-primary);
    font-size: 21px;
    scroll-margin-top: 20px;
  }

  :deep(h3) {
    margin: 27px 0 8px;
    color: var(--text-primary);
    font-size: 17px;
    scroll-margin-top: 20px;
  }

  :deep(p),
  :deep(ul),
  :deep(ol) {
    margin: 10px 0;
  }

  :deep(a) {
    color: var(--brand-600);
    text-decoration: none;

    &:hover {
      text-decoration: underline;
    }
  }

  :deep(blockquote) {
    margin: 18px 0;
    padding: 12px 16px;
    border-left: 4px solid var(--brand-400);
    border-radius: 0 8px 8px 0;
    background: var(--brand-50);

    p {
      margin: 0;
    }
  }

  :deep(pre) {
    overflow-x: auto;
    padding: 15px;
    border-radius: 9px;
    background: #17212b;
    color: #e6edf3;
  }

  :deep(code) {
    font-family: var(--font-mono);
  }

  :deep(:not(pre) > code) {
    padding: 2px 5px;
    border-radius: 4px;
    background: var(--gray-100);
    color: var(--brand-700);
  }

  :deep(table) {
    display: block;
    width: 100%;
    overflow-x: auto;
    border-collapse: collapse;
  }

  :deep(th),
  :deep(td) {
    min-width: 120px;
    padding: 9px 12px;
    border: 1px solid var(--border-base);
    text-align: left;
  }

  :deep(th) {
    background: var(--gray-50);
    color: var(--text-primary);
  }

  :deep(img) {
    display: block;
    max-width: 100%;
    height: auto;
    margin: 16px auto 8px;
    border: 1px solid var(--border-light);
    border-radius: 10px;
  }
}

.manual-outline button {
  display: block;
  padding: 6px 8px;
  font-size: 13px;
  line-height: 1.4;

  &.sub {
    padding-left: 20px;
    color: var(--text-secondary);
    font-size: 12px;
  }

  &.active {
    background: var(--brand-50);
    color: var(--brand-700);
    font-weight: 600;
  }
}

.article-pagination {
  display: flex;
  justify-content: space-between;
  gap: 20px;
  margin-top: 44px;
  padding-top: 20px;
  border-top: 1px solid var(--border-light);

  button {
    display: flex;
    align-items: center;
    gap: 9px;
    max-width: 46%;
    padding: 10px;
    border: 0;
    border-radius: 8px;
    background: transparent;
    color: var(--text-primary);
    text-align: left;
    cursor: pointer;

    &:hover {
      background: var(--bg-hover);
    }

    &.next {
      text-align: right;
    }
  }

  small {
    display: block;
    margin-bottom: 2px;
    color: var(--text-secondary);
  }
}

.manual-not-found {
  grid-column: 2 / 4;
  display: flex;
  min-height: 420px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: var(--text-secondary);

  > i {
    font-size: 38px;
  }

  h2 {
    margin: 14px 0 0;
    color: var(--text-primary);
  }
}

@media (max-width: 1180px) {
  .manual-shell {
    grid-template-columns: 210px minmax(0, 1fr);
  }

  .manual-outline {
    display: none;
  }
}

@media (max-width: 760px) {
  .manual-page {
    padding: 18px 12px 30px;
  }

  .manual-header {
    flex-wrap: wrap;
    align-items: flex-start;

    p,
    .manual-eyebrow {
      display: none;
    }

    h1 {
      font-size: 23px;
    }
  }

  .manual-shell {
    display: block;
  }

  .manual-sidebar {
    position: static;
    max-height: none;
    margin-bottom: 12px;
  }

  .manual-sidebar nav {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 180px), 1fr));
    gap: 0 8px;
  }

  .manual-article {
    min-height: auto;
    padding: 24px 18px;
  }

  .article-pagination button {
    max-width: 48%;
  }
}
</style>
