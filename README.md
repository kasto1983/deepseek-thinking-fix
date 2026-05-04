# DeepSeek Thinking Fix 🧠

Fix DeepSeek V4 Flash/Pro thinking mode 400 error in multi-turn conversations.

**Problem:** DeepSeek V4 Flash/Pro throws 400 error when `reasoning_content` is not passed back on assistant messages during multi-turn tool-call conversations.

**Solution:** This Hermes Agent plugin automatically backfills `reasoning_content` on all assistant messages before sending to the API — covering the main loop, cron jobs, gateway sessions, and auxiliary tasks.

## Install

```bash
mkdir -p ~/.hermes/plugins/deepseek-thinking-fix
cp -r * ~/.hermes/plugins/deepseek-thinking-fix/
```

Then add to your Hermes config:
```yaml
plugins:
  enabled: [deepseek-thinking-fix]
```

## Features

- ✅ Auto-backfill `reasoning_content` on all assistant messages
- ✅ Deep copy to prevent shared dict mutation
- ✅ Multi-vendor field cleanup (removes `reasoning_content` for non-DeepSeek models)
- ✅ Persistence field repair (reasoning ↔ reasoning_content)
- ✅ Explicit `thinking:disabled` parameter when not in thinking mode
- ✅ Covers all code paths: main loop, cron, gateway, auxiliary
- ✅ 10 unit tests included

## Verification

After installation, start a Hermes session with DeepSeek V4 Flash + thinking mode and run 3+ tool-call turns. No 400 errors = fix working.

## License

MIT
