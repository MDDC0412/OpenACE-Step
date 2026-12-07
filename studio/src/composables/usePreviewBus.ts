/**
 * 试听通道协调（极简总线）。
 *
 * 页面上同时存在三处会发声的东西：
 *   1. 底部作品库播放器（`stores/player.ts`）
 *   2. 素材试听（`SourceAudioPicker`）
 *   3. 波形试听（`WaveformSelect` 里的 WaveSurfer）
 * 它们各自持有 Audio 元素，互不相识，会出现两路声音叠加。这里只做一件事：
 * 「谁开始播，谁把别人停掉」，不接管播放本身。
 */

type Stopper = () => void

const stoppers = new Set<Stopper>()

/**
 * 注册一个「停止自己」的回调。
 *
 * @param stop 组件自己的停止方法
 * @returns 取消注册的函数（在 onBeforeUnmount 里调用）
 */
export function registerPreviewStopper(stop: Stopper): () => void {
  stoppers.add(stop)
  return () => {
    stoppers.delete(stop)
  }
}

/**
 * 停掉除 `except` 之外的所有试听通道。
 *
 * @param except 调用方自己的停止方法（可选），避免把自己也停掉
 */
export function stopOtherPreviews(except?: Stopper): void {
  for (const stop of stoppers) {
    if (stop !== except) {
      try {
        stop()
      } catch {
        // 单个组件清理失败不能影响其他通道
      }
    }
  }
}
