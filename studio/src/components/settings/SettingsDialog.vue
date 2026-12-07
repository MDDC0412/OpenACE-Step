<script setup lang="ts">
/**
 * SettingsDialog —— 页面内设置：LLM 润色 / 图片模型（封面生成）。
 *
 * 改完保存即生效（后端热加载），不需要重启桥接服务。
 * 密钥只显示尾部提示，留空表示「不修改」。
 */

import { computed, ref, watch } from 'vue'

import AppIcon from '@/components/ui/AppIcon.vue'
import { useSettingsStore } from '@/stores/settings'
import { useUiStore } from '@/stores/ui'

const settings = useSettingsStore()
const ui = useUiStore()

interface LlmForm {
  base_url: string
  model: string
  timeout: number | string
  api_key: string
}
interface ImageForm extends LlmForm {
  path: string
}

const llm = ref<LlmForm>({ base_url: '', model: '', timeout: 60, api_key: '' })
const image = ref<ImageForm>({ base_url: '', model: '', path: '/images/generations', timeout: 180, api_key: '' })

watch(
  () => settings.view,
  (view) => {
    if (!view) return
    llm.value = {
      base_url: view.llm.base_url,
      model: view.llm.model,
      timeout: view.llm.timeout,
      api_key: '',
    }
    image.value = {
      base_url: view.image.base_url,
      model: view.image.model,
      path: view.image.path,
      timeout: view.image.timeout,
      api_key: '',
    }
  },
  { immediate: true },
)

const llmKeyHint = computed(() =>
  settings.view?.llm.has_key ? `已保存 ${settings.view.llm.hint}，留空不修改` : '未设置',
)
const imageKeyHint = computed(() =>
  settings.view?.image.has_key ? `已保存 ${settings.view.image.hint}，留空不修改` : '未设置',
)

function close(): void {
  settings.closeDialog()
}

/** 空串表示「不修改」，这里转成 null 交给后端 */
function keyPatch(value: string): string | null {
  return value.trim() === '' ? null : value.trim()
}

/**
 * 只提交**改动过**的字段。
 * 这样「未配置图片模型」时不会把空的 model 发过去（后端会校验非空而 400），
 * 也避免把用户没动的值覆盖掉。
 */
/**
 * 超时输入框可能被清空、填 0 或超范围：统一规范成后端允许的值。
 * 不清洗的话，清空后 Number('') = 0，保存会收到「必须在 5-120 之间」的 400。
 */
function normalizeTimeout(value: number | string, fallback: number, low: number, high: number): number {
  const parsed = Number(value)
  if (!Number.isFinite(parsed) || parsed <= 0) return fallback
  return Math.min(high, Math.max(low, Math.round(parsed)))
}

function diffOf(
  form: LlmForm,
  current: { base_url: string; model: string; timeout: number },
  timeoutFallback: number,
  timeoutLow: number,
  timeoutHigh: number,
) {
  const patch: Record<string, string | number> = {}
  if (form.base_url.trim() !== current.base_url) patch.base_url = form.base_url.trim()
  if (form.model.trim() !== current.model) patch.model = form.model.trim()
  const timeout = normalizeTimeout(form.timeout, timeoutFallback, timeoutLow, timeoutHigh)
  if (timeout !== current.timeout) patch.timeout = timeout
  return patch
}

/** 当前表单值（供「测试连接」按输入内容实测，而不是测已保存的旧配置） */
function formSnapshot() {
  // 密钥输入框留空 = 沿用已保存的 key，传 null 让后端保留（不能传空串，那会被当成清空）
  const llmKey = llm.value.api_key.trim() || null
  const imageKey = image.value.api_key.trim() || null
  return {
    llm: {
      base_url: llm.value.base_url.trim(),
      model: llm.value.model.trim(),
      timeout: normalizeTimeout(llm.value.timeout, 60, 5, 120),
      api_key: llmKey,
    },
    image: {
      base_url: image.value.base_url.trim(),
      model: image.value.model.trim(),
      path: image.value.path.trim() || '/images/generations',
      timeout: normalizeTimeout(image.value.timeout, 180, 5, 600),
      api_key: imageKey,
    },
  }
}

async function submit(): Promise<void> {
  const view = settings.view
  if (!view) return
  const llmPatch = diffOf(llm.value, view.llm, 60, 5, 120)
  const imagePatch = diffOf(image.value, view.image, 180, 5, 600)
  if (image.value.path.trim() !== view.image.path) imagePatch.path = image.value.path.trim()
  const llmKey = keyPatch(llm.value.api_key)
  const imageKey = keyPatch(image.value.api_key)
  if (llmKey !== null) llmPatch.api_key = llmKey
  if (imageKey !== null) imagePatch.api_key = imageKey

  if (Object.keys(llmPatch).length === 0 && Object.keys(imagePatch).length === 0) {
    ui.notify('没有需要保存的修改')
    close()
    return
  }
  const ok = await settings.save({ llm: llmPatch, image: imagePatch })
  if (ok) {
    llm.value.api_key = ''
    image.value.api_key = ''
    ui.notify('设置已保存，立即生效')
    close()
  }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="settings.open" class="overlay" @click.self="close" @keydown.esc="close">
      <section class="dialog" role="dialog" aria-modal="true" aria-labelledby="settings-title">
        <header class="dialog__head">
          <h2 id="settings-title" class="dialog__title">设置</h2>
          <button type="button" class="dialog__close" aria-label="关闭设置" @click="close">
            <AppIcon name="close" :size="16" />
          </button>
        </header>

        <div class="dialog__body">
          <p v-if="settings.error" class="banner banner--error">{{ settings.error }}</p>

          <!-- LLM 润色 -->
          <section class="group">
            <div class="group__head">
              <h3 class="group__title">LLM 润色</h3>
              <span class="chip" :class="{ 'chip--ok': settings.view?.llm.ready }">
                {{ settings.view?.llm.ready ? '已配置' : '未配置' }}
              </span>
            </div>
            <p class="group__desc">灵感模式的「一句话 → 结构化参数」由它完成；未配置时直接用你的原话出歌。</p>
            <label class="row">
              <span class="row__label">Base URL</span>
              <input v-model="llm.base_url" class="row__input" type="text" placeholder="https://example.com/v1" />
            </label>
            <label class="row">
              <span class="row__label">模型</span>
              <input v-model="llm.model" class="row__input" type="text" placeholder="gpt-4o-mini" />
            </label>
            <label class="row">
              <span class="row__label">API Key</span>
              <input v-model="llm.api_key" class="row__input" type="password" :placeholder="llmKeyHint" autocomplete="off" />
            </label>
            <label class="row">
              <span class="row__label">超时（秒）</span>
              <input v-model="llm.timeout" class="row__input" type="number" min="5" max="120" />
            </label>
          </section>

          <!-- 图片模型 -->
          <section class="group">
            <div class="group__head">
              <h3 class="group__title">图片模型（封面）</h3>
              <span class="chip" :class="{ 'chip--ok': settings.view?.image.ready }">
                {{ settings.view?.image.ready ? '已配置' : '未配置' }}
              </span>
            </div>
            <p class="group__desc">作品封面可以由它按提示词生成；也可以直接上传自己的图片。</p>
            <label class="row">
              <span class="row__label">Base URL</span>
              <input v-model="image.base_url" class="row__input" type="text" placeholder="http://127.0.0.1:8080/v1" />
            </label>
            <label class="row">
              <span class="row__label">模型</span>
              <input v-model="image.model" class="row__input" type="text" placeholder="gpt-image-1" />
            </label>
            <label class="row">
              <span class="row__label">请求路径</span>
              <input v-model="image.path" class="row__input" type="text" placeholder="/images/generations" />
            </label>
            <label class="row">
              <span class="row__label">API Key</span>
              <input v-model="image.api_key" class="row__input" type="password" :placeholder="imageKeyHint" autocomplete="off" />
            </label>
            <label class="row">
              <span class="row__label">超时（秒）</span>
              <input v-model="image.timeout" class="row__input" type="number" min="10" max="600" />
            </label>
          </section>

          <div v-if="settings.testResult" class="banner">
            <p>LLM：{{ settings.testResult.llm.ok ? '连接正常' : '连接失败' }} —— {{ settings.testResult.llm.message }}</p>
            <p>图片：{{ settings.testResult.image.ok ? '连接正常' : '连接失败' }} —— {{ settings.testResult.image.message }}</p>
          </div>
        </div>

        <footer class="dialog__foot">
          <button type="button" class="btn" :disabled="settings.testing" @click="settings.runTest(formSnapshot())">
            {{ settings.testing ? '测试中…' : '测试连接' }}
          </button>
          <button type="button" class="btn btn--primary" :disabled="settings.saving" @click="submit">
            {{ settings.saving ? '保存中…' : '保存' }}
          </button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-toast);
  display: grid;
  place-items: center;
  padding: var(--gap-3xl);
  background: rgb(0 0 0 / 62%);
}

.dialog {
  display: flex;
  flex-direction: column;
  width: min(560px, 100%);
  max-height: 86vh;
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  background: var(--surface);
  box-shadow: var(--shadow-pop);
  overflow: hidden;
}

.dialog__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18px 20px 12px;
}

.dialog__title {
  font-size: var(--fs-18);
  font-weight: var(--fw-semibold);
  color: var(--text-1);
}

.dialog__close {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-pill);
  color: var(--text-3);
}

.dialog__close:hover {
  background: var(--surface-2);
  color: var(--text-1);
}

.dialog__body {
  display: flex;
  flex-direction: column;
  gap: var(--gap-2xl);
  padding: 0 20px 16px;
  overflow-y: auto;
}

.group {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px;
  border: 1px solid var(--surface-3);
  border-radius: var(--radius-tile);
  background: var(--bg);
}

.group__head {
  display: flex;
  align-items: center;
  gap: var(--gap-md);
}

.group__title {
  font-size: var(--fs-15);
  font-weight: var(--fw-semibold);
  color: var(--text-1);
}

.group__desc {
  font-size: var(--fs-12);
  line-height: 1.6;
  color: var(--text-3);
}

.chip {
  padding: 1px 8px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-3);
  font-size: var(--fs-11);
}

.chip--ok {
  background: var(--accent-soft);
  color: var(--text-1);
}

.row {
  display: flex;
  align-items: center;
  gap: var(--gap-lg);
}

.row__label {
  width: 84px;
  flex: none;
  font-size: var(--fs-13);
  color: var(--text-3);
}

.row__input {
  flex: 1;
  min-width: 0;
  height: 38px;
  padding: 0 12px;
  border: 1px solid transparent;
  border-radius: var(--radius-thumb);
  background: var(--surface-2);
  color: var(--text-1);
  font-size: var(--fs-13);
}

.row__input:focus {
  border-color: var(--accent);
}

.banner {
  padding: 10px 14px;
  border-radius: var(--radius-thumb);
  background: var(--surface-2);
  color: var(--text-2);
  font-size: var(--fs-12);
  line-height: 1.7;
}

.banner--error {
  color: var(--danger);
}

.dialog__foot {
  display: flex;
  justify-content: flex-end;
  gap: var(--gap-md);
  padding: 12px 20px 18px;
  border-top: 1px solid var(--border);
}

.btn {
  height: 36px;
  padding: 0 18px;
  border-radius: var(--radius-pill);
  background: var(--surface-2);
  color: var(--text-1);
  font-size: var(--fs-13);
}

.btn:hover:not(:disabled) {
  background: var(--surface-3);
}

.btn--primary {
  background: var(--accent);
  color: var(--on-accent);
}

.btn--primary:hover:not(:disabled) {
  background: var(--accent-hover);
}

.btn:disabled {
  opacity: 0.6;
  cursor: default;
}
</style>
