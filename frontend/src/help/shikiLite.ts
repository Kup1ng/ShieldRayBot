/**
 * Syntax highlighting for the guide's code blocks. HeroUI Pro's CodeBlock imports `codeToTokens` from
 * "shiki", whose full build ships every grammar (about 17 MB of chunks in the export) and compiles
 * WebAssembly, which the panel's content security policy refuses. `next.config.ts` points "shiki" at
 * this module instead: the same function over the JavaScript regex engine with only the grammars and
 * themes the guide uses. An unknown language shows as plain text. Add a grammar here before using its
 * fence name in a guide page.
 */
import { createHighlighterCore, type HighlighterCore } from "shiki/core";
import { createJavaScriptRegexEngine } from "shiki/engine/javascript";

type TokenOptions = NonNullable<Parameters<HighlighterCore["codeToTokens"]>[1]>;

const LANGUAGE_ALIASES: Record<string, string> = { sh: "bash", shell: "bash", zsh: "bash", env: "dotenv", md: "markdown", yml: "yaml" };
const PLAIN_TEXT = "text";

let highlighter: Promise<HighlighterCore> | null = null;

function loadHighlighter(): Promise<HighlighterCore> {
  highlighter ??= createHighlighterCore({
    engine: createJavaScriptRegexEngine(),
    themes: [import("shiki/themes/github-light.mjs"), import("shiki/themes/github-dark.mjs")],
    langs: [
      import("shiki/langs/bash.mjs"),
      import("shiki/langs/dotenv.mjs"),
      import("shiki/langs/json.mjs"),
      import("shiki/langs/markdown.mjs"),
      import("shiki/langs/nginx.mjs"),
      import("shiki/langs/yaml.mjs"),
    ],
  });
  return highlighter;
}

function resolveLanguage(lang: string, loaded: string[]): string {
  const name = LANGUAGE_ALIASES[lang] ?? lang;
  return loaded.includes(name) ? name : PLAIN_TEXT;
}

export async function codeToTokens(code: string, options: TokenOptions) {
  const engine = await loadHighlighter();
  const lang = resolveLanguage(String(options.lang ?? PLAIN_TEXT), engine.getLoadedLanguages());
  return engine.codeToTokens(code, { ...options, lang });
}
