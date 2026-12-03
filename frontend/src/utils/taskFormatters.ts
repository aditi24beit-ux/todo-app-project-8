const DEMO_TITLE_PREFIX_REGEX = /^\[ML-DEMO\]\s*/;
const DEMO_DESC_SUFFIX_REGEX = /\s*\[ml-demo-seed\]$/;

export function formatTaskTitle(title: string): string {
  return title.replace(DEMO_TITLE_PREFIX_REGEX, '').trim();
}

export function formatTaskDescription(description?: string | null): string {
  if (!description) return '';
  return description.replace(DEMO_DESC_SUFFIX_REGEX, '').trim();
}
