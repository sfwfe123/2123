# 发布到 GitHub

本机没有 `gh` CLI，也没有任何已保存的 GitHub 凭据（无 `~/.ssh`、无 `~/.git-credentials`、无 credential helper、无 `GH_TOKEN`），所以推送这一步需要你提供一次认证。仓库本身已经就绪：`main` 分支、3 个提交、工作区干净。

## 方式 A：你给一个 PAT（最快）

1. 打开 https://github.com/settings/tokens ，Generate new token (classic)，勾 `repo`，生成后复制。
2. 把 token 发给我，我执行：

```bash
git remote add origin https://github.com/<你的用户名>/workbuddy-unarmor.git
git push -u origin main
```

或者你自己在本机终端跑这两条，密码处粘贴 token。

## 方式 B：你先建空仓库

1. https://github.com/new → Repository name 填 `workbuddy-unarmor`，**不要**勾 Add a README / .gitignore / license。
2. 告诉我你的用户名，我把 remote 配好；推送仍需 token。

## 方式 C：装了 gh 之后一条命令

```powershell
winget install --id GitHub.cli
gh auth login
cd "E:\垃圾文件\workbuddy\workbuddy-unarmor"
gh repo create workbuddy-unarmor --public --source=. --remote=origin --push
```

`scripts/publish.ps1` 封装了同样的流程：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/publish.ps1 -User <你的用户名>
```

## 仓库当前状态

```
13cda8b release 0.1.1: json-validity guard, watcher retry, in-place write fallback
eb67827 fix: stop IMPORTANT-line regex from swallowing JSON structure
204fd86 workbuddy-unarmor 0.1.0
```

`main` 分支，工作区干净，`unarmor verify` → `PASS checked=76 dirty=0`。