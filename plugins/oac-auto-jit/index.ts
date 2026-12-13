/**
 * oac.auto-jit — OpenCode V2 server plugin for progressive Auto-JIT skill routing
 * and inline /profile mode switching.
 */
import { Plugin } from "@opencode/plugin"
import { appendFileSync } from "node:fs"
import { join, dirname } from "node:path"
import setupRuntime from "./runtime.mjs"

function resolvePluginDir() {
  try {
    const p = decodeURIComponent(
      new URL(import.meta.url).pathname.replace(/^\/(?=[A-Za-z]:)/, ""),
    )
    return dirname(p)
  } catch {
    return "."
  }
}

function fileLog(pluginDir: string, msg: string) {
  try {
    appendFileSync(
      join(pluginDir, "runtime.log"),
      `${new Date().toISOString()} ${msg}\n`,
    )
  } catch {}
}

export default Plugin.define({
  id: "oac.auto-jit",
  async setup(ctx) {
    const pluginDir = resolvePluginDir()
    fileLog(pluginDir, "setup start")
    try {
      const runtime = await setupRuntime(ctx, { pluginDir })
      return () => {
        try {
          void Promise.resolve(runtime?.unload?.()).catch?.(() => {})
        } catch {}
      }
    } catch (e) {
      fileLog(pluginDir, `setup FAILED: ${e}`)
      return undefined
    }
  },
})
