<script lang="ts">
  /** A filter's dropdown in Bridge's own shapes (#528), in place of the
   *  browser's select, which is drawn by the system and matched nothing else
   *  on the page. A button that shows the choice, and a list under it: one
   *  line for "every", then one per value with how many it holds.
   *
   *  The list closes on a choice, on Escape, and on a press anywhere else.
   *  Up and Down move through it. It turns to the right edge of its button
   *  when it would run out of the nearest `data-filter-bounds` ancestor (a
   *  narrow side panel), so it never widens what it sits in. */
  import { tick } from "svelte";
  import UiIcon from "./UiIcon.svelte";

  /** What is filtered, for assistive technology: "Severity". */
  export let label: string;
  /** The chosen value; "" is no filter. */
  export let value = "";
  /** The words of the no-filter choice: "Every severity". */
  export let all: string;
  export let options: { value: string; label?: string; count?: number; tone?: string }[] = [];

  let open = false;
  let alignEnd = false;
  let root: HTMLDivElement;
  let pick: HTMLButtonElement;

  $: current = options.find((option) => option.value === value);
  $: shown = value === "" ? all : current?.label ?? value;

  async function toggle(): Promise<void> {
    open = !open;
    if (!open) return;
    alignEnd = false;
    await tick();
    const menu = root?.querySelector<HTMLElement>(".menu");
    if (!menu) return;
    const bounds = (root.closest("[data-filter-bounds]") ?? document.documentElement).getBoundingClientRect();
    alignEnd = root.getBoundingClientRect().left + menu.getBoundingClientRect().width > bounds.right - 4;
  }

  function choose(next: string): void {
    value = next;
    open = false;
    pick?.focus();
  }

  function onKeydown(event: KeyboardEvent): void {
    if (!open) return;
    if (event.key === "Escape") {
      // A dialog under this closes on Escape too: this one is the list's.
      event.preventDefault();
      event.stopPropagation();
      open = false;
      pick?.focus();
      return;
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const items = [...root.querySelectorAll<HTMLButtonElement>(".option")];
    const at = items.indexOf(document.activeElement as HTMLButtonElement);
    const next = event.key === "ArrowDown" ? Math.min(items.length - 1, at + 1) : Math.max(0, at < 0 ? 0 : at - 1);
    items[next]?.focus();
  }

  function onFocusOut(event: FocusEvent): void {
    if (!(event.relatedTarget instanceof Node) || !root.contains(event.relatedTarget)) open = false;
  }

  // A press outside closes the list. Not left to focus alone: where a click
  // does not focus a button, nothing would ever blur.
  function onWindowPointerDown(event: PointerEvent): void {
    if (open && event.target instanceof Node && !root.contains(event.target)) open = false;
  }
</script>

<svelte:window on:pointerdown={onWindowPointerDown} />

<!-- svelte-ignore a11y-no-static-element-interactions -->
<div class="filter-select" class:chosen={value !== ""} bind:this={root} on:focusout={onFocusOut} on:keydown={onKeydown}>
  <button type="button" class="pick" bind:this={pick} aria-haspopup="listbox" aria-expanded={open}
    aria-label={`${label}: ${shown}`} on:click={toggle}>
    <span class="value">{shown}</span>
    <span class="chevron" class:open aria-hidden="true"><UiIcon name="chevronDown" /></span>
  </button>
  {#if open}
    <div class="menu" class:end={alignEnd} role="listbox" aria-label={label}>
      <button type="button" class="option" role="option" aria-selected={value === ""} on:click={() => choose("")}>
        <span class="name">{all}</span>
        {#if value === ""}<span class="tick" aria-hidden="true"><UiIcon name="check" /></span>{/if}
      </button>
      {#each options as option (option.value)}
        <button type="button" class="option" role="option" aria-selected={value === option.value} on:click={() => choose(option.value)}>
          {#if option.tone !== undefined}<span class="dot {option.tone}" aria-hidden="true"></span>{/if}
          <span class="name">{option.label ?? option.value}</span>
          {#if option.count !== undefined}<span class="count">{option.count.toLocaleString()}</span>{/if}
          {#if value === option.value}<span class="tick" aria-hidden="true"><UiIcon name="check" /></span>{/if}
        </button>
      {/each}
    </div>
  {/if}
</div>

<style>
  .filter-select { position: relative; display: inline-flex; min-width: 0; }
  .pick { display: inline-flex; align-items: center; gap: 4px; min-width: 0; max-width: 100%; height: 30px; padding: 0 6px 0 11px; box-sizing: border-box; border: 1px solid var(--border-strong); border-radius: 8px; background: var(--surface); color: var(--text); font: inherit; font-size: var(--fs-2xs); font-weight: 600; cursor: pointer; transition: border-color .15s, background .15s, color .15s; }
  .pick:hover, .pick[aria-expanded="true"] { border-color: var(--accent); }
  .pick:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .chosen .pick { border-color: var(--accent); background: var(--accent-bg); color: var(--accent); }
  .value { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .chevron { display: inline-grid; place-items: center; flex: none; color: var(--text-2); transition: transform .15s; }
  .chosen .chevron { color: var(--accent); }
  .chevron.open { transform: rotate(180deg); }
  .chevron :global(svg) { width: 15px; height: 15px; }
  .menu { position: absolute; z-index: var(--z-dropdown); top: calc(100% + 5px); left: 0; display: flex; flex-direction: column; gap: 1px; min-width: max(100%, 168px); width: max-content; max-width: 280px; max-height: 280px; overflow-y: auto; overscroll-behavior: contain; padding: 5px; box-sizing: border-box; border: 1px solid var(--border-strong); border-radius: 10px; background: var(--surface); box-shadow: 0 10px 25px rgba(25, 35, 55, .16); }
  .menu.end { left: auto; right: 0; }
  .option { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 30px; padding: 4px 8px; border: 0; border-radius: 7px; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-2xs); text-align: left; cursor: pointer; }
  .option:hover, .option:focus-visible { background: var(--accent-bg); outline: none; }
  .option[aria-selected="true"] { color: var(--accent); font-weight: 650; }
  .name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
  .count { flex: none; min-width: 20px; padding: 0 6px; border-radius: 9px; background: var(--surface-2); color: var(--text-2); font-size: var(--fs-3xs); font-weight: 650; line-height: 18px; text-align: center; font-variant-numeric: tabular-nums; }
  .tick { display: inline-grid; place-items: center; flex: none; color: var(--accent); }
  .tick :global(svg) { width: 14px; height: 14px; }
  .dot { flex: none; width: 8px; height: 8px; border-radius: 50%; background: var(--border-strong); }
  .dot.danger { background: var(--danger); }
  .dot.warning { background: var(--warning); }
  @media (prefers-reduced-motion: reduce) { .pick, .chevron { transition: none; } }
</style>
