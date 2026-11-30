<script lang="ts">
  import LanguageQaHistoryList from "./LanguageQaHistoryList.svelte";
  import UiIcon from "./UiIcon.svelte";

  export let projectPath: string;
  export let chapter: string;
  export let verse: string;
  export let onClose: () => void;
</script>

<svelte:window on:keydown={(event) => event.key === "Escape" && onClose()} />

<div
  class="overlay"
  role="presentation"
  on:click={(event) => event.target === event.currentTarget && onClose()}
>
  <section class="popup" role="dialog" aria-modal="true" aria-label={`Language QA history for verse ${chapter}:${verse}`}>
    <header>
      <div class="eyebrow">LANGUAGE QA</div>
      <span class="headword">Decision history</span>
      <span class="ref">{chapter}:{verse}</span>
      <button class="ui-icon-btn" on:click={onClose} aria-label="Close Language QA history"><UiIcon name="close" /></button>
    </header>
    <LanguageQaHistoryList {projectPath} {chapter} {verse} />
  </section>
</div>

<style>
  .overlay {
    position: fixed; inset: 0; z-index: var(--z-dialog-over-dialog); background: rgba(15, 20, 26, .58);
    display: grid; place-items: center; padding: 24px;
  }
  .popup {
    width: min(480px, 100%); max-height: calc(100vh - 48px);
    overflow-y: auto; overflow-x: hidden;
    background: var(--surface); border-radius: 14px; box-shadow: 0 16px 40px rgba(25, 35, 55, .25);
    padding: 18px; color: var(--text); cursor: default; font-size: var(--fs-sm);
  }
  header {
    display: flex; flex-wrap: wrap; align-items: flex-start; gap: 10px;
    border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 12px;
  }
  .eyebrow { color: var(--accent); font-size: var(--fs-2xs); letter-spacing: .12em; font-weight: 800; flex: 0 0 100%; }
  .headword { font-size: var(--fs-lg); font-weight: 700; flex: 1; min-width: 0; align-self: center; }
  .ref { font-size: var(--fs-xs); color: var(--text-3); font-weight: 700; align-self: center; }
</style>
