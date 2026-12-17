# tools/ci

`docs-check` 工作流已启用，定义在 [`.github/workflows/docs-check.yml`](../../.github/workflows/docs-check.yml)。本目录不再存放工作流副本。

## 检查项

`docs-check.yml` 做两件事：

- `tools/check_links.py`：校验 Markdown 里的相对链接是否可达；
- 扫描 `templates/` 下的 `.cmd` / `.vbs` 是否纯 ASCII——中文 Windows 按 GBK
  解析批处理文件，任何非 ASCII 字节都会被当成命令执行。

## 踩坑记录：为什么曾经放这里（"待启用"）

GitHub 规定：通过 **contents API / git trees / GraphQL** 创建或修改
`.github/workflows/*` 需要 token 带独立的 `workflow` scope。本机 gh 会话的
scope 只有 `gist, read:org, repo`，缺 `workflow` 时这些 API 写操作一律返回
**404（不是 403）**，很容易误判成"仓库没有写权限"。

**关键教训**：这个 scope 限制只作用于 API 路径，不作用于 **SSH push**。
remote 是 `git@github.com:` 时，用普通 `git mv` + `git push` 就能创建
`.github/workflows/*`，无需补 scope、也无需网页端手动建。之前绕了一大圈，
是因为把"API 写失败"错当成了"工作流不能落地"。

如果哪天 remote 换成 HTTPS（`https://github.com/...`，走 token 认证），
才需要补 scope：
```
gh auth refresh -h github.com -s workflow
```
