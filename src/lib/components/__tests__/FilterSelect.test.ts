import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/svelte";

import FilterSelect from "../FilterSelect.svelte";

const OPTIONS = [
  { value: "High", tone: "danger", count: 4 },
  { value: "Medium", tone: "warning", count: 25 },
  { value: "Low", tone: "", count: 1200 },
];

function mount(value = "") {
  return render(FilterSelect, { props: { label: "Severity", all: "Every severity", value, options: OPTIONS } });
}

const button = () => screen.getByRole("button", { name: /^Severity:/ });

// #528: Bridge's own dropdown for a filter, in place of the system's select.
describe("FilterSelect", () => {
  it("shows the choice on its button, and the list only when asked", async () => {
    mount();
    expect(button()).toHaveAccessibleName("Severity: Every severity");
    expect(button().getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("listbox")).toBeNull();
    await fireEvent.click(button());
    expect(button().getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("listbox", { name: "Severity" })).toBeInTheDocument();
    expect(screen.getAllByRole("option").map((option) => option.textContent?.replace(/\s+/g, " ").trim()))
      .toEqual(["Every severity", "High 4", "Medium 25", "Low 1,200"]);
    expect(screen.getByRole("option", { name: /^Every severity/ }).getAttribute("aria-selected")).toBe("true");
  });

  it("takes a choice, closes, and says it on the button; the first line clears it", async () => {
    mount();
    await fireEvent.click(button());
    await fireEvent.click(screen.getByRole("option", { name: /^Medium/ }));
    expect(screen.queryByRole("listbox")).toBeNull();
    expect(button()).toHaveAccessibleName("Severity: Medium");
    expect(button().closest(".filter-select")?.classList.contains("chosen")).toBe(true);
    await fireEvent.click(button());
    expect(screen.getByRole("option", { name: /^Medium/ }).getAttribute("aria-selected")).toBe("true");
    await fireEvent.click(screen.getByRole("option", { name: /^Every severity/ }));
    expect(button()).toHaveAccessibleName("Severity: Every severity");
    expect(button().closest(".filter-select")?.classList.contains("chosen")).toBe(false);
  });

  it("closes on Escape without letting a dialog under it close too, and on a press outside", async () => {
    mount();
    await fireEvent.click(button());
    const escape = new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true });
    screen.getByRole("listbox").dispatchEvent(escape);
    await Promise.resolve();
    expect(escape.defaultPrevented).toBe(true);
    expect(screen.queryByRole("listbox")).toBeNull();
    await fireEvent.click(button());
    await fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("moves through the list with the arrow keys", async () => {
    mount();
    await fireEvent.click(button());
    const list = screen.getByRole("listbox");
    await fireEvent.keyDown(list, { key: "ArrowDown" });
    expect(document.activeElement).toBe(screen.getByRole("option", { name: /^Every severity/ }));
    await fireEvent.keyDown(list, { key: "ArrowDown" });
    await fireEvent.keyDown(list, { key: "ArrowDown" });
    expect(document.activeElement).toBe(screen.getByRole("option", { name: /^Medium/ }));
    await fireEvent.keyDown(list, { key: "ArrowUp" });
    expect(document.activeElement).toBe(screen.getByRole("option", { name: /^High/ }));
  });

  it("still names a chosen value its list no longer holds", () => {
    render(FilterSelect, { props: { label: "Issue type", all: "Every issue type", value: "Style", options: [] } });
    expect(screen.getByRole("button", { name: "Issue type: Style" })).toBeInTheDocument();
  });
});
