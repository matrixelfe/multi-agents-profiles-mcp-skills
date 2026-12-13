/**
 * OpenCode V2 runtime for oac.auto-jit.
 * - Zero overhead on trivial chats (0 injected skills).
 * - Progressive Cold Vault JIT injection per session without mutating global ~/.agents/skills.
 * - Supports inline `/profile [auto|core-lean|android|web|...|pin <skill>|unpin <skill>]`.
 */
import { appendFileSync } from "node:fs"
import { join } from "node:path"
import { randomUUID } from "node:crypto"
import { execFile } from "node:child_process"

const AGENT_TOOLING_BIN = "agent-tooling"
const MEMORY_QUERY_RE =
  /\b(últim[oa]\s+trabajo|ultimo\s+trabajo|qué\s+hicimos|que\s+hicimos|recuerdas|memoria|pmb|otra\s+sesi[oó]n|en\s+qu[eé]\s+quedamos|historial|decisi[oó]n\s+anterior|qu[eé]\s+pas[oó]\s+con|antigravity|codex|openchamber|last\s+work|what\s+did\s+we\s+do|remember|previous\s+session|cross[- ]client)\b/i

export function defaultRunTooling(args, timeoutMs = 4500) {
  return new Promise((resolve, reject) => {
    execFile(
      AGENT_TOOLING_BIN,
      args,
      { timeout: timeoutMs, windowsHide: true, maxBuffer: 256 * 1024 },
      (err, stdout, stderr) => {
        if (err) return reject(err)
        try {
          resolve(JSON.parse(stdout))
        } catch (parseErr) {
          reject(new Error(`Invalid JSON from agent-tooling: ${stderr || parseErr.message}`))
        }
      },
    )
  })
}

export function parseProfileCommand(text) {
  const trimmed = (text || "").trim()
  if (!/^\/profile(\s|$)/i.test(trimmed)) return null
  const parts = trimmed.split(/\s+/).slice(1)
  if (parts.length === 0 || parts[0].toLowerCase() === "status" || parts[0].toLowerCase() === "get") {
    return { action: "get" }
  }
  const sub = parts[0].toLowerCase()
  if (sub === "pin" && parts[1]) return { action: "pin", skill: parts[1] }
  if (sub === "unpin" && parts[1]) return { action: "unpin", skill: parts[1] }
  if (sub === "auto") return { action: "set", target: "auto" }
  if (sub === "manual" && parts[1]) return { action: "set", target: "manual", profile: parts[1] }
  return { action: "set", target: sub }
}

export default async function setupRuntime(ctx, { pluginDir, deps = {} } = {}) {
  const iid = randomUUID().slice(0, 8)
  const log = (reason, fields = {}) => {
    const line = JSON.stringify({ time: new Date().toISOString(), iid, reason, ...fields })
    try {
      appendFileSync(join(pluginDir, "runtime.log"), line + "\n")
    } catch {}
    deps.log?.({ iid, reason, ...fields })
  }

  const d = {
    registerPromptHook: (cb) => ctx.session.hook("prompt", cb),
    getSession: (input) => ctx.session.get(input),
    runTooling: defaultRunTooling,
    ...deps,
  }

  const injectedBySession = new Map()
  const registrations = []
  let disposed = false

  async function resolveWorkspace(sid) {
    try {
      const s = await d.getSession({ sessionID: sid })
      const dir = s?.data?.directory ?? s?.directory ?? ctx?.location?.directory ?? null
      return typeof dir === "string" && dir.trim() ? dir.trim() : null
    } catch {
      return ctx?.location?.directory ?? null
    }
  }

  async function promptHook(event) {
    if (disposed) return
    const sid = event?.sessionID
    if (typeof sid !== "string" || !sid) return
    const text = event?.prompt?.text ?? ""
    if (!text.trim()) return
    // Avoid double-injecting on synthetic/internal prompts
    if (text.includes("[auto-jit]") || text.startsWith("[project-docs sync]")) return

    const cmd = parseProfileCommand(text)
    if (cmd) {
      try {
        let cliArgs = ["mode", "get"]
        if (cmd.action === "set") {
          cliArgs = ["mode", "set", cmd.target]
          if (cmd.profile) cliArgs.push("--profile", cmd.profile)
        } else if (cmd.action === "pin") {
          cliArgs = ["mode", "pin", cmd.skill]
        } else if (cmd.action === "unpin") {
          cliArgs = ["mode", "unpin", cmd.skill]
        }
        const res = await d.runTooling(cliArgs)
        const activeProf = res?.active_profile_state?.active_profile ?? res?.manual_profile ?? "core-lean"
        const activeCount = res?.active_profile_state?.active_skills_count ?? "?"
        const pinned = (res?.pinned_skills || []).join(", ") || "none"
        event.prompt.text = [
          text,
          "",
          `[auto-jit] /profile executed successfully.`,
          `- Mode: ${res?.mode}`,
          `- Active baseline profile: ${activeProf} (${activeCount} active skills)`,
          `- Pinned JIT skills: ${pinned}`,
          `- Available profiles: ${(res?.available_profiles || []).join(", ")}`,
          "Confirm this updated configuration concisely to the user.",
        ].join("\n")
        log("profile-cmd", { sid, action: cmd.action, mode: res?.mode, activeProf })
      } catch (err) {
        log("profile-cmd-error", { sid, action: cmd.action })
      }
      return
    }

    try {
      const ws = await resolveWorkspace(sid)
      if (!injectedBySession.has(sid)) injectedBySession.set(sid, new Set())
      const already = injectedBySession.get(sid)
      const cliArgs = [
        "auto-route",
        "--task",
        text.slice(0, 2000),
        "--client",
        "openchamber:opencode-runtime",
      ]
      if (ws) cliArgs.push("--workspace", ws)
      if (already.size > 0) cliArgs.push("--already-injected", [...already].join(","))

      const res = await d.runTooling(cliArgs)
      const skills = Array.isArray(res?.inject_skills) ? res.inject_skills : []
      const blocks = []
      if (skills.length > 0 && res?.prompt_block) {
        for (const s of skills) {
          if (s?.name) already.add(s.name)
        }
        blocks.push(res.prompt_block)
      }
      if (MEMORY_QUERY_RE.test(text)) {
        blocks.push(
          "[pmb-recall] The user is asking about prior/cross-client work or memory. Call `pmb-shared` (`recall` / `session_brief`) FIRST before answering (do not rely only on `ctx_search`/`context-mode`).",
        )
      }
      if (blocks.length > 0) {
        event.prompt.text = `${text}\n\n${blocks.join("\n\n")}`
        log("auto-jit-injected", {
          sid,
          mode: res?.mode,
          count: skills.length,
          skills: skills.map((s) => s.name),
          pmbRecallHint: MEMORY_QUERY_RE.test(text),
        })
      } else {
        log("auto-jit-noop", {
          sid,
          mode: res?.mode,
          hasAction: Boolean(res?.has_action_intent),
        })
      }
    } catch {
      log("auto-jit-error-failopen", { sid })
    }
  }

  registrations.push(
    await d.registerPromptHook(async (ev) => {
      try {
        await promptHook(ev)
      } catch {
        log("prompt-hook-unhandled")
      }
    }),
  )
  log("ready")

  return {
    unload: async () => {
      if (disposed) return
      disposed = true
      await Promise.allSettled(registrations.map((r) => r?.dispose?.()))
      log("unloaded")
    },
    _inspect: { injectedBySession, promptHook },
  }
}
