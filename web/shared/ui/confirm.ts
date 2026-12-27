import i18n from "i18next";

/**
 * Ask before something that can't be undone. Resolves true only when the action was chosen.
 *
 * Used instead of window.confirm(), which the desktop app's web view never shows: there it
 * answers "no" at once, so the button would seem dead. A native <dialog> keeps the focus inside
 * and closes on Escape; Cancel has the focus, so a stray Enter deletes nothing.
 */
export function confirmAction(message: string, action = i18n.t("Delete")): Promise<boolean> {
  return new Promise((resolve) => {
    const dialog = document.createElement("dialog");
    dialog.setAttribute("role", "alertdialog");
    dialog.setAttribute("aria-label", message);
    dialog.className =
      "m-auto w-full max-w-sm rounded-2xl border border-[var(--border)] bg-[var(--card)] p-5 text-[var(--foreground)] shadow-xl backdrop:bg-[var(--overlay)]";
    const text = document.createElement("p");
    text.className = "mb-4 text-sm";
    text.textContent = message;
    const row = document.createElement("div");
    row.className = "flex items-center justify-end gap-2";

    let answered = false;
    const answer = (value: boolean) => {
      if (answered) return;
      answered = true;
      dialog.remove();
      resolve(value);
    };
    const button = (label: string, value: boolean, style: string) => {
      const node = document.createElement("button");
      node.type = "button";
      node.textContent = label;
      node.className = `rounded-lg px-3 py-1.5 text-sm ${style}`;
      node.addEventListener("click", () => answer(value));
      row.append(node);
      return node;
    };
    const cancel = button(i18n.t("Cancel"), false, "text-[var(--muted-foreground)] hover:text-[var(--foreground)]");
    button(action, true, "bg-red-600 font-medium text-white hover:bg-red-700");

    // Keys pressed here are the dialog's, not shortcuts of the page behind it.
    dialog.addEventListener("keydown", (event) => event.stopPropagation());
    dialog.addEventListener("close", () => answer(false));
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) answer(false);
    });
    dialog.append(text, row);
    document.body.append(dialog);
    dialog.showModal();
    cancel.focus();
  });
}
