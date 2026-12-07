<script setup lang="ts">
/**
 * StyleTagPicker —— 风格候选标签（对应官方 Custom 的「建议 Style 标签」）。
 *
 * `v-model` 直接绑 caption 字符串：点标签把英文关键词追加进 caption，再点一次移除。
 * 读写前统一走 `clean()`，保证逗号/空格规范、不重复插入同一关键词。
 */

interface TagGroup {
  label: string
  tags: string[]
}

const GROUPS: TagGroup[] = [
  { label: '风格', tags: ['lo-fi', 'pop', 'rock', 'jazz', 'electronic', 'folk', 'orchestral', 'ambient'] },
  { label: '情绪', tags: ['warm', 'melancholic', 'energetic', 'relaxed', 'mysterious', 'hopeful'] },
  { label: '乐器', tags: ['piano', 'acoustic guitar', 'strings', 'synth', 'drums', 'saxophone', 'music box'] },
  { label: '音色', tags: ['clean', 'analog', 'vintage', 'distorted', 'wide stereo'] },
]

const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

/** 关键词匹配：前后不能紧贴字母/数字/连字符，避免 piano 命中 pianoforte、pop 命中 synth-pop */
function keywordPattern(keyword: string, flags = 'i'): RegExp {
  const escaped = keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return new RegExp(`(^|[^a-z0-9-])${escaped}(?![a-z0-9-])`, flags)
}

function isActive(keyword: string): boolean {
  return keywordPattern(keyword).test(props.modelValue)
}

/** 规整 caption：按中英文逗号切分、去多余空白、丢掉空项 */
function clean(text: string): string {
  return text
    .split(/[,，]/)
    .map((part) => part.replace(/\s+/g, ' ').trim())
    .filter(Boolean)
    .join(', ')
}

function toggle(keyword: string): void {
  if (isActive(keyword)) {
    // 混在整句里的关键词（如 "warm lo-fi piano"）只删掉词本身，再重新规整
    emit('update:modelValue', clean(props.modelValue.replace(keywordPattern(keyword, 'gi'), '$1')))
    return
  }
  const next = clean(`${props.modelValue}, ${keyword}`)
  // 与 textarea 的 maxlength 对齐：超长就不插入，避免静默截断关键词
  if (next.length <= 600) emit('update:modelValue', next)
}
</script>

<template>
  <div class="picker">
    <div v-for="group in GROUPS" :key="group.label" class="pgroup">
      <span class="pgroup__label">{{ group.label }}</span>
      <div class="pgroup__tags">
        <button
          v-for="tag in group.tags"
          :key="tag"
          class="tag"
          :class="{ 'is-on': isActive(tag) }"
          type="button"
          :aria-pressed="isActive(tag)"
          @click="toggle(tag)"
        >
          {{ tag }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.picker {
  display: flex;
  flex-direction: column;
  gap: var(--gap-md);
  margin-top: var(--gap-lg);
}

.pgroup {
  display: flex;
  align-items: flex-start;
  gap: var(--gap-md);
}

.pgroup__label {
  flex: none;
  width: 26px;
  line-height: 26px;
  color: var(--text-4);
  font-size: var(--fs-11);
}

.pgroup__tags {
  display: flex;
  flex-wrap: wrap;
  gap: var(--gap-sm);
  min-width: 0;
}

.tag {
  height: 26px;
  padding: 0 10px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-11);
  white-space: nowrap;
  transition:
    background var(--dur-fast) var(--ease-out),
    color var(--dur-fast) var(--ease-out);
}

.tag:hover {
  background: var(--surface-2-hover);
  color: var(--text-1);
}

.tag.is-on {
  background: var(--accent-soft);
  color: var(--text-1);
}
</style>
