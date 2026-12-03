<script lang="ts">
  /** The pages of one finished print preview (#533), in a scrolling list. A
   *  page is fetched as SVG when it comes into or near view, shown as an
   *  image, and let go again when far away, so a long book costs what is on
   *  screen. */
  import { onMount } from "svelte";
  import { bridge } from "../api/bridgeClient";
  import { pageWindow, releaseSvgUrl, svgUrl } from "../printPreview";

  /** The preview to show; "" for none. A new id starts again from page 1. */
  export let jobId = "";
  export let pages = 0;
  /** A page's size in points, to keep its shape before its image arrives. */
  export let pageWidthPt: number | null = null;
  export let pageHeightPt: number | null = null;
  /** The page a reader is on, for the caller's "Page n of m". */
  export let currentPage = 0;
  export let onError: (message: string) => void = () => {};

  const PAGE_GAP = 14;
  /** Pages kept as images; the rest are fetched again when scrolled back to. */
  const KEEP_PAGES = 16;

  let viewport: HTMLDivElement | null = null;
  let scrollTop = 0;
  let viewportHeight = 600;
  let viewportWidth = 700;
  let images: Record<number, string> = {};
  let shownJob = "";
  let fetching = false;
  let closed = false;

  onMount(() => {
    const resize = typeof ResizeObserver !== "undefined" && viewport ? new ResizeObserver(() => measure()) : null;
    if (resize && viewport) resize.observe(viewport);
    measure();
    return () => { closed = true; resize?.disconnect(); dropImages(); };
  });

  function measure(): void {
    if (!viewport) return;
    viewportHeight = viewport.clientHeight || viewportHeight;
    viewportWidth = viewport.clientWidth || viewportWidth;
  }

  function dropImages(): void {
    for (const url of Object.values(images)) releaseSvgUrl(url);
    images = {};
  }

  $: if (jobId !== shownJob) {
    shownJob = jobId;
    dropImages();
    scrollTop = 0;
    if (viewport) viewport.scrollTop = 0;
  }

  $: ready = Boolean(jobId) && pages > 0;
  $: ratio = pageWidthPt && pageHeightPt ? pageHeightPt / pageWidthPt : 1.414;
  $: pageWidth = Math.max(240, Math.min(820, viewportWidth - 28));
  $: pageHeight = Math.round(pageWidth * ratio);
  $: shown = ready ? pageWindow(pages, pageHeight, PAGE_GAP, scrollTop, viewportHeight) : { pages: [], topPad: 0, bottomPad: 0 };
  $: currentPage = ready ? Math.min(pages, Math.floor((scrollTop + viewportHeight / 3) / (pageHeight + PAGE_GAP)) + 1) : 0;
  $: if (ready && shown.pages.length) void fetchPages(jobId, shown.pages);

  /** Fetch the pages in view that are not held yet, one at a time: the engine
   *  answers one request at a time, and the list may have moved on meanwhile. */
  async function fetchPages(forJob: string, wanted: number[]): Promise<void> {
    if (fetching || !forJob) return;
    fetching = true;
    let failed = false;
    try {
      for (const page of wanted) {
        if (closed || jobId !== forJob) return;
        if (images[page]) continue;
        const loaded = await bridge.printPreviewPage(forJob, page);
        if (closed || jobId !== forJob) return;
        const next = { ...images, [page]: svgUrl(loaded.svg) };
        // Keep what is in view; let go of the pages furthest from it.
        const held = Object.keys(next).map(Number);
        if (held.length > KEEP_PAGES) {
          const centre = wanted[Math.floor(wanted.length / 2)] ?? page;
          for (const far of held.sort((a, b) => Math.abs(b - centre) - Math.abs(a - centre)).slice(0, held.length - KEEP_PAGES)) {
            if (wanted.includes(far)) continue;
            releaseSvgUrl(next[far]);
            delete next[far];
          }
        }
        images = next;
      }
    } catch (e) {
      // A page of a preview that was replaced while it was being read is
      // gone with that preview: not an error of the one now shown.
      if (jobId === forJob) {
        failed = true;
        onError(e instanceof Error ? e.message : String(e));
      }
    } finally {
      fetching = false;
      if (!closed && ready && shown.pages.some((page) => !images[page])) {
        // Another preview took this one's place while a page was being read:
        // its own request was turned away then, so it is made now. Or the
        // window moved on, in the same preview.
        if (jobId !== forJob) void fetchPages(jobId, shown.pages);
        else if (!failed) void fetchPages(forJob, shown.pages);
      }
    }
  }

  function onScroll(event: Event): void {
    scrollTop = (event.currentTarget as HTMLDivElement).scrollTop;
  }
</script>

<!-- Focusable so the pages can be scrolled from the keyboard. -->
<!-- svelte-ignore a11y-no-noninteractive-tabindex -->
<div class="viewport" bind:this={viewport} on:scroll={onScroll} tabindex="0" role="group" aria-label="Preview pages">
  {#if ready}
    <div class="sheet-list" style={`padding-top:${shown.topPad}px;padding-bottom:${shown.bottomPad}px`}>
      {#each shown.pages as page (page)}
        <div class="sheet" style={`width:${pageWidth}px;height:${pageHeight}px;margin-bottom:${PAGE_GAP}px`}>
          {#if images[page]}
            <img src={images[page]} alt={`Page ${page}`} width={pageWidth} height={pageHeight} draggable="false" />
          {:else}
            <span class="loading-page">Page {page}</span>
          {/if}
        </div>
      {/each}
    </div>
  {:else}
    <slot />
  {/if}
</div>

<style>
  .viewport { flex: 1; min-height: 0; min-width: 0; overflow: auto; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--border); padding: 14px; }
  .viewport:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .sheet-list { display: flex; flex-direction: column; align-items: center; }
  /* A printed page is black on white whatever the app's theme. */
  .sheet { flex-shrink: 0; display: grid; place-items: center; background: #fff; box-shadow: 0 1px 6px rgba(25, 35, 55, .22); }
  .sheet img { display: block; width: 100%; height: 100%; user-select: none; }
  .loading-page { color: #8a8f98; font-size: var(--fs-2xs); }
</style>
