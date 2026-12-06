"""In-process QuickJS sandbox implementing the Postman-compatible pm.* scripting contract.

Security & Thread-Safety:
- Each execution creates an isolated quickjs.Context() with zero host FS/network/process APIs.
- Enforces hard wall-clock timeout (set_time_limit), memory cap (32 MiB), and stack cap (512 KiB).
- 100% thread-safe: zero shared QuickJS state across worker threads.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional

import quickjs

from app.core.models import (
    ConsoleLogEntry,
    ExecutionResponse,
    KeyValueRow,
    RequestModel,
    TestAssertionResult,
    utc_now_iso,
)
from app.core.variables import VariableScopes

DEFAULT_TIMEOUT_SEC = 5.0
DEFAULT_MEMORY_LIMIT_BYTES = 32 * 1024 * 1024  # 32 MiB
DEFAULT_STACK_LIMIT_BYTES = 512 * 1024  # 512 KiB

# Pure-JS pm.* + Chai-style pm.expect runtime injected into each isolated QuickJS context.
_PM_BOOTSTRAP_JS = r"""
(function() {
  const state = JSON.parse(__rf_initial_json);
  const logs = [];
  const tests = [];

  function formatArg(a) {
    if (a === undefined) return "undefined";
    if (a === null) return "null";
    if (typeof a === "string") return a;
    if (a instanceof Error) return a.stack || a.message || String(a);
    try { return JSON.stringify(a); } catch (_) { return String(a); }
  }

  globalThis.console = {
    log: function() {
      const msg = Array.prototype.map.call(arguments, formatArg).join(" ");
      logs.push({ level: "log", message: msg });
    },
    warn: function() {
      const msg = Array.prototype.map.call(arguments, formatArg).join(" ");
      logs.push({ level: "warn", message: msg });
    },
    error: function() {
      const msg = Array.prototype.map.call(arguments, formatArg).join(" ");
      logs.push({ level: "error", message: msg });
    }
  };

  function resolveDynamic(key) {
    if (key === "$guid" || key === "$randomUUID") {
      return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function(c) {
        const r = (Math.random() * 16) | 0;
        const v = c === "x" ? r : (r & 0x3) | 0x8;
        return v.toString(16);
      });
    }
    if (key === "$timestamp") return String(Math.floor(Date.now() / 1000));
    if (key === "$isoTimestamp") return new Date().toISOString();
    if (key === "$randomInt") return String(Math.floor(Math.random() * 1001));
    if (key === "$randomEmail") {
      const names = ["alex","sam","jordan","taylor","morgan","casey","riley","quinn"];
      return names[Math.floor(Math.random() * names.length)] + Math.floor(Math.random() * 9999) + "@example.com";
    }
    return undefined;
  }

  function makeScope(store, mutations) {
    return {
      get: function(key) {
        return Object.prototype.hasOwnProperty.call(store, key) ? store[key] : undefined;
      },
      set: function(key, val) {
        const strVal = val === undefined || val === null ? "" : String(val);
        store[key] = strVal;
        if (mutations) mutations[key] = strVal;
      },
      unset: function(key) {
        delete store[key];
        if (mutations) mutations[key] = null;
      },
      has: function(key) {
        return Object.prototype.hasOwnProperty.call(store, key);
      },
      toObject: function() {
        return Object.assign({}, store);
      },
      clear: function() {
        for (const k of Object.keys(store)) {
          delete store[k];
          if (mutations) mutations[k] = null;
        }
      }
    };
  }

  const envScope = makeScope(state.env, state.env_mutations);
  const colScope = makeScope(state.collection, state.collection_mutations);
  const globalScope = makeScope(state.globals, state.global_mutations);

  const variablesScope = {
    get: function(key) {
      if (Object.prototype.hasOwnProperty.call(state.local, key)) return state.local[key];
      if (Object.prototype.hasOwnProperty.call(state.env, key)) return state.env[key];
      if (Object.prototype.hasOwnProperty.call(state.folder, key)) return state.folder[key];
      if (Object.prototype.hasOwnProperty.call(state.collection, key)) return state.collection[key];
      if (Object.prototype.hasOwnProperty.call(state.globals, key)) return state.globals[key];
      if (typeof key === "string" && key.startsWith("$")) {
        return resolveDynamic(key);
      }
      return undefined;
    },
    set: function(key, val) {
      state.local[key] = val === undefined || val === null ? "" : String(val);
    },
    unset: function(key) {
      delete state.local[key];
    },
    has: function(key) {
      return variablesScope.get(key) !== undefined;
    },
    toObject: function() {
      return Object.assign({}, state.globals, state.collection, state.folder, state.env, state.local);
    },
    replaceIn: function(template) {
      if (typeof template !== "string") return String(template);
      return template.replace(/\{\{\s*([^{}\s]+)\s*\}\}/g, function(full, name) {
        const v = variablesScope.get(name);
        return v === undefined ? full : String(v);
      });
    }
  };

  function makeKVList(arr) {
    return {
      get: function(key) {
        const lk = String(key).toLowerCase();
        const found = arr.find(x => x.enabled !== false && String(x.key).toLowerCase() === lk);
        return found ? found.value : undefined;
      },
      has: function(key) {
        const lk = String(key).toLowerCase();
        return arr.some(x => x.enabled !== false && String(x.key).toLowerCase() === lk);
      },
      add: function(item) {
        if (typeof item === "string") {
          const idx = item.indexOf(":");
          if (idx > 0) {
            arr.push({ key: item.slice(0, idx).trim(), value: item.slice(idx + 1).trim(), enabled: true, description: "", type: "text" });
          }
          return;
        }
        if (item && item.key !== undefined) {
          arr.push({ key: String(item.key), value: String(item.value ?? ""), enabled: true, description: String(item.description || ""), type: item.type || "text" });
        }
      },
      upsert: function(item) {
        if (!item || item.key === undefined) return;
        const lk = String(item.key).toLowerCase();
        const existing = arr.find(x => String(x.key).toLowerCase() === lk);
        if (existing) {
          existing.value = String(item.value ?? "");
          existing.enabled = true;
        } else {
          arr.push({ key: String(item.key), value: String(item.value ?? ""), enabled: true, description: String(item.description || ""), type: item.type || "text" });
        }
      },
      remove: function(key) {
        const lk = String(key).toLowerCase();
        for (let i = arr.length - 1; i >= 0; i--) {
          if (String(arr[i].key).toLowerCase() === lk) arr.splice(i, 1);
        }
      },
      all: function() {
        return arr.filter(x => x.enabled !== false).map(x => ({ key: x.key, value: x.value }));
      },
      toObject: function() {
        const obj = {};
        for (const x of arr) {
          if (x.enabled !== false) obj[x.key] = x.value;
        }
        return obj;
      }
    };
  }

  const reqHeaders = makeKVList(state.request.headers);
  const reqQuery = makeKVList(state.request.params);

  const reqUrlObj = {
    get raw() { return state.request.url; },
    set raw(v) { state.request.url = String(v); },
    query: reqQuery,
    toString: function() { return state.request.url; },
    update: function(v) { state.request.url = String(v); }
  };

  const pmRequest = {
    get url() { return reqUrlObj; },
    set url(v) { state.request.url = typeof v === "string" ? v : String(v && v.raw !== undefined ? v.raw : v); },
    get method() { return state.request.method; },
    set method(v) { state.request.method = String(v).toUpperCase(); },
    headers: reqHeaders,
    query: reqQuery,
    body: {
      get mode() { return state.request.body.mode; },
      set mode(v) { state.request.body.mode = String(v); },
      get raw() { return state.request.body.raw; },
      set raw(v) { state.request.body.raw = String(v); },
      update: function(v) {
        if (typeof v === "string") {
          state.request.body.mode = "raw";
          state.request.body.raw = v;
        } else if (v && typeof v === "object") {
          if (v.mode) state.request.body.mode = String(v.mode);
          if (v.raw !== undefined) state.request.body.raw = String(v.raw);
        }
      },
      toString: function() { return state.request.body.raw || ""; }
    }
  };

  function deepEqual(a, b) {
    if (a === b) return true;
    if (Number.isNaN(a) && Number.isNaN(b)) return true;
    if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
    if (Array.isArray(a) !== Array.isArray(b)) return false;
    const keysA = Object.keys(a);
    const keysB = Object.keys(b);
    if (keysA.length !== keysB.length) return false;
    for (const k of keysA) {
      if (!Object.prototype.hasOwnProperty.call(b, k)) return false;
      if (!deepEqual(a[k], b[k])) return false;
    }
    return true;
  }

  function typeOfValue(v) {
    if (v === null) return "null";
    if (Array.isArray(v)) return "array";
    if (v instanceof RegExp) return "regexp";
    if (v instanceof Date) return "date";
    return typeof v;
  }

  function createExpect(actual) {
    let negated = false;
    let isDeep = false;
    let current = actual;

    function assert(cond, posMsg, negMsg) {
      const ok = negated ? !cond : Boolean(cond);
      if (!ok) {
        throw new Error(negated ? negMsg : posMsg);
      }
      return api;
    }

    const api = {
      equal: function(exp) {
        const pass = isDeep ? deepEqual(current, exp) : current === exp;
        return assert(pass, `Expected ${formatArg(current)} to equal ${formatArg(exp)}`, `Expected ${formatArg(current)} not to equal ${formatArg(exp)}`);
      },
      eq: function(exp) { return api.equal(exp); },
      equals: function(exp) { return api.equal(exp); },
      eql: function(exp) {
        return assert(deepEqual(current, exp), `Expected ${formatArg(current)} to deeply equal ${formatArg(exp)}`, `Expected ${formatArg(current)} not to deeply equal ${formatArg(exp)}`);
      },
      a: function(typeName) {
        const t = typeOfValue(current);
        const want = String(typeName).toLowerCase();
        return assert(t === want, `Expected ${formatArg(current)} to be a ${want} (got ${t})`, `Expected ${formatArg(current)} not to be a ${want}`);
      },
      an: function(typeName) { return api.a(typeName); },
      include: function(val) {
        let pass = false;
        if (typeof current === "string") pass = current.indexOf(String(val)) !== -1;
        else if (Array.isArray(current)) pass = current.some(item => isDeep ? deepEqual(item, val) : item === val);
        else if (current && typeof current === "object" && val && typeof val === "object") {
          pass = Object.keys(val).every(k => Object.prototype.hasOwnProperty.call(current, k) && deepEqual(current[k], val[k]));
        }
        return assert(pass, `Expected ${formatArg(current)} to include ${formatArg(val)}`, `Expected ${formatArg(current)} not to include ${formatArg(val)}`);
      },
      includes: function(v) { return api.include(v); },
      contain: function(v) { return api.include(v); },
      contains: function(v) { return api.include(v); },
      property: function(name, val) {
        const hasProp = current !== null && current !== undefined && (name in Object(current));
        assert(hasProp, `Expected object to have property '${name}'`, `Expected object not to have property '${name}'`);
        if (arguments.length >= 2) {
          const pv = current[name];
          const match = isDeep ? deepEqual(pv, val) : pv === val;
          assert(match, `Expected property '${name}' to equal ${formatArg(val)} (got ${formatArg(pv)})`, `Expected property '${name}' not to equal ${formatArg(val)}`);
        }
        current = hasProp ? current[name] : undefined;
        return api;
      },
      keys: function() {
        const expected = Array.isArray(arguments[0]) ? arguments[0] : Array.prototype.slice.call(arguments);
        const actualKeys = current && typeof current === "object" ? Object.keys(current) : [];
        const pass = expected.length === actualKeys.length && expected.every(k => actualKeys.indexOf(k) !== -1);
        return assert(pass, `Expected keys ${formatArg(expected)} (got ${formatArg(actualKeys)})`, `Expected not to have keys ${formatArg(expected)}`);
      },
      lengthOf: function(n) {
        const len = current && current.length !== undefined ? current.length : -1;
        return assert(len === n, `Expected length ${n} (got ${len})`, `Expected length not to be ${n}`);
      },
      length: function(n) { return api.lengthOf(n); },
      below: function(n) { return assert(current < n, `Expected ${current} to be below ${n}`, `Expected ${current} not to be below ${n}`); },
      lt: function(n) { return api.below(n); },
      most: function(n) { return assert(current <= n, `Expected ${current} to be at most ${n}`, `Expected ${current} not to be at most ${n}`); },
      lte: function(n) { return api.most(n); },
      above: function(n) { return assert(current > n, `Expected ${current} to be above ${n}`, `Expected ${current} not to be above ${n}`); },
      gt: function(n) { return api.above(n); },
      least: function(n) { return assert(current >= n, `Expected ${current} to be at least ${n}`, `Expected ${current} not to be at least ${n}`); },
      gte: function(n) { return api.least(n); },
      within: function(lo, hi) { return assert(current >= lo && current <= hi, `Expected ${current} to be within ${lo}..${hi}`, `Expected ${current} not to be within ${lo}..${hi}`); },
      match: function(re) {
        const regex = re instanceof RegExp ? re : new RegExp(re);
        return assert(regex.test(String(current)), `Expected ${formatArg(current)} to match ${regex}`, `Expected ${formatArg(current)} not to match ${regex}`);
      },
      status: function(codeOrText) {
        const pass = typeof codeOrText === "number"
          ? (current && current.code === codeOrText)
          : (current && String(current.status) === String(codeOrText));
        return assert(pass, `Expected response status ${codeOrText} (got ${current && current.code})`, `Expected response status not to be ${codeOrText}`);
      },
      header: function(name, expectedVal) {
        const val = current && current.headers && current.headers.get ? current.headers.get(name) : undefined;
        const has = val !== undefined;
        assert(has, `Expected header '${name}' to exist`, `Expected header '${name}' not to exist`);
        if (arguments.length >= 2) {
          assert(val === expectedVal, `Expected header '${name}' to equal '${expectedVal}' (got '${val}')`, `Expected header '${name}' not to equal '${expectedVal}'`);
        }
        return api;
      },
      throw: function(expected) {
        let threw = false;
        let err = null;
        try { current(); } catch (e) { threw = true; err = e; }
        assert(threw, "Expected function to throw", "Expected function not to throw");
        if (threw && expected !== undefined) {
          const msg = err && err.message ? err.message : String(err);
          const pass = expected instanceof RegExp ? expected.test(msg) : msg.indexOf(String(expected)) !== -1;
          assert(pass, `Expected error '${msg}' to match ${expected}`, `Expected error '${msg}' not to match ${expected}`);
        }
        return api;
      }
    };

    const chainGetters = ["to", "be", "been", "is", "that", "which", "and", "has", "have", "with", "at", "of", "same", "but", "does", "still"];
    for (const g of chainGetters) {
      Object.defineProperty(api, g, { get: function() { return api; } });
    }
    Object.defineProperty(api, "not", { get: function() { negated = !negated; return api; } });
    Object.defineProperty(api, "deep", { get: function() { isDeep = true; return api; } });
    Object.defineProperty(api, "ok", { get: function() { return assert(Boolean(current), `Expected ${formatArg(current)} to be truthy`, `Expected ${formatArg(current)} to be falsy`); } });
    Object.defineProperty(api, "true", { get: function() { return assert(current === true, `Expected ${formatArg(current)} to be true`, `Expected ${formatArg(current)} not to be true`); } });
    Object.defineProperty(api, "false", { get: function() { return assert(current === false, `Expected ${formatArg(current)} to be false`, `Expected ${formatArg(current)} not to be false`); } });
    Object.defineProperty(api, "null", { get: function() { return assert(current === null, `Expected ${formatArg(current)} to be null`, `Expected ${formatArg(current)} not to be null`); } });
    Object.defineProperty(api, "undefined", { get: function() { return assert(current === undefined, `Expected ${formatArg(current)} to be undefined`, `Expected ${formatArg(current)} not to be undefined`); } });
    Object.defineProperty(api, "exist", { get: function() { return assert(current !== null && current !== undefined, `Expected ${formatArg(current)} to exist`, `Expected ${formatArg(current)} not to exist`); } });
    Object.defineProperty(api, "empty", {
      get: function() {
        let isEmpty = false;
        if (typeof current === "string" || Array.isArray(current)) isEmpty = current.length === 0;
        else if (current && typeof current === "object") isEmpty = Object.keys(current).length === 0;
        return assert(isEmpty, `Expected ${formatArg(current)} to be empty`, `Expected ${formatArg(current)} not to be empty`);
      }
    });
    Object.defineProperty(api, "json", {
      get: function() {
        let valid = false;
        try {
          if (current && typeof current.json === "function") { current.json(); valid = true; }
          else if (typeof current === "string") { JSON.parse(current); valid = true; }
        } catch (_) { valid = false; }
        return assert(valid, "Expected valid JSON body", "Expected body not to be valid JSON");
      }
    });

    return api;
  }

  let pmResponse = undefined;
  if (state.response) {
    const respHeaders = makeKVList(state.response.headers.map(h => ({ key: h[0], value: h[1], enabled: true })));
    pmResponse = {
      code: state.response.code,
      status: state.response.status,
      headers: respHeaders,
      responseTime: state.response.responseTime,
      responseSize: state.response.responseSize,
      text: function() { return state.response.body_text; },
      json: function() { return JSON.parse(state.response.body_text); }
    };
    Object.defineProperty(pmResponse, "to", {
      get: function() { return createExpect(pmResponse); }
    });
  }

  globalThis.pm = {
    environment: envScope,
    collectionVariables: colScope,
    globals: globalScope,
    variables: variablesScope,
    request: pmRequest,
    response: pmResponse,
    expect: createExpect,
    test: function(name, fn) {
      const testName = String(name || "Unnamed Test");
      try {
        fn();
        tests.push({ name: testName, passed: true, error: null });
      } catch (err) {
        tests.push({ name: testName, passed: false, error: err && err.message ? String(err.message) : String(err) });
      }
    }
  };

  // Export state extractor for Python host
  globalThis.__rf_export = function() {
    return JSON.stringify({
      local: state.local,
      env: state.env,
      collection: state.collection,
      globals: state.globals,
      env_mutations: state.env_mutations,
      collection_mutations: state.collection_mutations,
      global_mutations: state.global_mutations,
      request: state.request,
      tests: tests,
      logs: logs
    });
  };
})();
"""


@dataclass
class ScriptExecutionResult:
    tests: list[TestAssertionResult] = field(default_factory=list)
    logs: list[ConsoleLogEntry] = field(default_factory=list)
    error: Optional[str] = None


def run_script(
    script_code: str,
    *,
    phase: Literal["pre-request", "post-response"],
    scopes: VariableScopes,
    request: RequestModel,
    response: Optional[ExecutionResponse] = None,
    timeout_sec: float = DEFAULT_TIMEOUT_SEC,
    memory_limit_bytes: int = DEFAULT_MEMORY_LIMIT_BYTES,
    on_log: Optional[Callable[[ConsoleLogEntry], None]] = None,
) -> ScriptExecutionResult:
    """Execute one JS script inside a fresh, strictly bounded QuickJS sandbox."""
    if not script_code or not script_code.strip():
        return ScriptExecutionResult()

    initial_state: dict[str, Any] = {
        "local": dict(scopes.local_vars),
        "env": dict(scopes.env_vars),
        "folder": dict(scopes.folder_vars),
        "collection": dict(scopes.collection_vars),
        "globals": dict(scopes.global_vars),
        "env_mutations": {},
        "collection_mutations": {},
        "global_mutations": {},
        "request": {
            "url": request.url,
            "method": request.method,
            "headers": [h.model_dump() for h in request.headers],
            "params": [p.model_dump() for p in request.params],
            "body": request.body.model_dump(),
        },
        "response": None,
    }
    if response is not None:
        initial_state["response"] = {
            "code": response.status_code,
            "status": response.status_text,
            "headers": response.headers,
            "body_text": response.body_text,
            "responseTime": response.timings.total_ms,
            "responseSize": response.total_bytes,
        }

    emitted_logs: list[ConsoleLogEntry] = []

    ctx = quickjs.Context()
    ctx.set_time_limit(timeout_sec)
    ctx.set_memory_limit(memory_limit_bytes)
    ctx.set_max_stack_size(DEFAULT_STACK_LIMIT_BYTES)
    ctx.set("__rf_initial_json", json.dumps(initial_state, separators=(",", ":")))

    script_error: Optional[str] = None
    try:
        ctx.eval(_PM_BOOTSTRAP_JS)
        ctx.eval(script_code)
    except quickjs.JSException as exc:
        err_msg = str(exc)
        if "interrupted" in err_msg.lower():
            script_error = f"Script timed out after {timeout_sec:.1f}s"
        else:
            script_error = err_msg
    except Exception as exc:
        script_error = f"{type(exc).__name__}: {exc}"

    tests: list[TestAssertionResult] = []
    # Extract whatever state/logs/tests succeeded prior to any error
    try:
        ctx.set_time_limit(1.0)
        exported_json = ctx.eval("__rf_export()")
        exported = json.loads(exported_json)

        for raw_log in exported.get("logs", []):
            lvl_raw = str(raw_log.get("level", "log"))
            lvl: Literal["log", "warn", "error"] = lvl_raw if lvl_raw in ("log", "warn", "error") else "log"
            entry = ConsoleLogEntry(level=lvl, message=str(raw_log.get("message", "")), source=phase, timestamp=utc_now_iso())
            emitted_logs.append(entry)
            if on_log is not None:
                try:
                    on_log(entry)
                except Exception:
                    pass

        # Merge variable updates back into VariableScopes
        scopes.local_vars = dict(exported.get("local", {}))
        scopes.env_vars = dict(exported.get("env", {}))
        scopes.collection_vars = dict(exported.get("collection", {}))
        scopes.global_vars = dict(exported.get("globals", {}))
        scopes.env_mutations.update(exported.get("env_mutations", {}))
        scopes.collection_mutations.update(exported.get("collection_mutations", {}))
        scopes.global_mutations.update(exported.get("global_mutations", {}))

        # Apply pm.request mutations during pre-request phase
        if phase == "pre-request":
            req_out = exported.get("request", {})
            if "url" in req_out:
                request.url = str(req_out["url"])
            if "method" in req_out:
                request.method = str(req_out["method"]).upper()
            if "headers" in req_out:
                request.headers = [KeyValueRow.model_validate(h) for h in req_out["headers"]]
            if "params" in req_out:
                request.params = [KeyValueRow.model_validate(p) for p in req_out["params"]]
            if "body" in req_out:
                body_out = req_out["body"]
                if "mode" in body_out:
                    request.body.mode = body_out["mode"]
                if "raw" in body_out:
                    request.body.raw = str(body_out["raw"])

        for t in exported.get("tests", []):
            tests.append(
                TestAssertionResult(
                    name=str(t.get("name", "Test")),
                    passed=bool(t.get("passed", False)),
                    error=t.get("error"),
                )
            )
    except Exception:
        # Context may have exhausted memory/stack; preserve error & logs safely
        pass

    if script_error is not None:
        err_entry = ConsoleLogEntry(level="error", message=f"[{phase}] {script_error}", source=phase, timestamp=utc_now_iso())
        emitted_logs.append(err_entry)
        if on_log is not None:
            try:
                on_log(err_entry)
            except Exception:
                pass

    return ScriptExecutionResult(tests=tests, logs=emitted_logs, error=script_error)
