# 15 · 仓库突然胖了：真凶通常不是历史，是 stash

> 场景：`.git` 目录 464 MB，`git count-objects` 报 `size-pack 453 MiB`。
> 但这个仓库只有一年多的提交，`git rev-list --objects --all` 算出可达对象总量约 23 MB。
> 差了 20 倍。第一反应是「历史里塞过大文件，得 rewrite history」——
> **真凶是三个星期前一次 `git stash`，它把一个 461 MB 的模型文件收进了「未跟踪文件快照」。**

## 结论（TL;DR）

**① 先分清「大」在哪一层，再决定要不要动历史。**

| 提问 | 命令 | 说明 |
|---|---|---|
| 仓库物理体积 | `du -sh .git` | 含所有 pack + 松散对象 |
| 打包体积 | `git count-objects -vH` | `size-pack` 是主体 |
| 可达历史体积 | `git rev-list --objects --all \| wc -l` | 对象数量级，配合 pack 里的尺寸看 |
| **单个最大对象** | `git verify-pack -v <idx> \| awk '$3+0>2000000'` | **这一条最有用** |

**如果 size-pack 远大于可达历史 → 不要动 history rewrite，先找「谁在钉住这个对象」。**

**② `git fsck --unreachable` 不报它，不代表它可达。**

`git fsck` 默认把 **reflog 和 index** 也算作根。所以一个对象可以：
- 不被任何分支、标签引用（`git log --all --find-object=<sha>` 查不到）
- 却仍被 reflog 里的某个旧提交钉住

于是进入最坑的状态：**`git gc --prune=now` 跑完，体积一点没降。**
（本人实测：464 MB → 463 MB，21 秒白跑。）

**③ `git stash` 会连同「未跟踪文件」一起打包，而 `.gitignore` 拦不住已经进过暂存区的历史。**

`git stash -u` 会额外创建两个提交：index 提交与 **untracked 提交**（`stash@{n}^3`）。
那个 461 MB 的模型当时还在工作区（后来才换成符号链接 + 加进 `.gitignore`），
于是被完整收进了 `^3` 里。`.gitignore` 只影响「以后会不会被添加」，**不会把已经进去的吐出来**。

## 定位步骤（15 分钟）

```bash
# 1. 找最大的对象（改 pack 名）
git verify-pack -v .git/objects/pack/pack-*.idx \
  | awk '$2!="chain" && $2!="delta" && $3+0>2000000 {printf "%s %s %.1fMB\n",$1,$2,$3/1048576}' \
  | sort -k3 -nr | head

# 2. 它到底在不在正常历史里
git log --all --oneline --find-object=<blob-sha>     # 空 = 不在任何分支/标签
git rev-list --objects --all | grep <blob-sha>        # 空 = 可达历史里没有

# 3. 那就沿 reflog 找（关键一步）
git reflog --all --format=%H | sort -u > /tmp/roots
git rev-list --objects $(cat /tmp/roots) | grep <blob-sha>
#   → 这次会直接打出路径，例如 cloud/models/xxx/model.bin

# 4. 确认钉住它的具体是哪个 commit（含 stash 的三个父）
for s in $(git stash list --format=%H); do
  for p in "$s" "$s^1" "$s^2" "$s^3"; do
    git cat-file -e "$p:<path>" 2>/dev/null && echo "命中: $s 父 $p"
  done
done
```

本例第 4 步输出：`STASH f88aace... 父 f88aace...^3 有该模型` —— 就是 `stash@{1}` 的未跟踪快照。

## 清理（先存档，再删）

```bash
# ① 先把三个 stash 的「已跟踪改动」导出成 patch（untracked 提交不在 patch 里，正好避开大文件）
git stash show -p --binary stash@{0} > backups/stash0.patch
git stash show -p --binary stash@{1} > backups/stash1.patch

# ② 确认大文件在磁盘上还有别的副本（本例是符号链接指向项目外的模型目录）
git check-ignore -v cloud/models/xxx/model.bin     # 确认已被忽略
ls -la cloud/models/                                # 确认符号链接/实体仍在

# ③ 丢掉钉住它的 stash（注意下标会顺移）
git stash drop stash@{1}

# ④ 现在 gc 才有意义
git gc --prune=now
```

结果：**464 MB → 35 MB**（21 秒），`git cat-file -e <blob>` 返回失败，确认已清除。

## 连带发现：备份比代码胖 20 倍

同一件事还会以另一个面貌出现在备份里：`git bundle create --all` 会**把可达的全部对象**打进去，
包括那个 461 MB 的模型。于是每天的自动备份都是 450 MB，
**23 个备份 = 7.6 GB，其中 96% 是同一个没人要的模型文件。**

所以「备份占了多少磁盘」是一个很好的哨兵指标：

```bash
ls -lhS backups/git/*.bundle | head -3     # 单个 bundle 明显大于 size-pack 就该查
```

清理顺序很重要：**先让仓库瘦下来，再重新打 bundle，最后才删旧 bundle**。
反过来的话，你会在一堆 450 MB 旧包里找不到「干净版本」。

## 三条纪律

1. 🔴 **先分辨层级再动刀**。体积 = 可达历史 / 未引用垃圾 / reflog 钉住 / stash 快照
   四种来源的处理方式完全不同，**只有第一种才需要 rewrite history**。
2. 🔴 **`gc --prune=now` 不是银弹**。跑完体积不变，说明对象被 reflog 或 stash 钉住，
   继续 gc 一万次也没用。先 `git rev-list --objects` 沿 reflog 根遍历。
3. 🔴 **`stash -u` 之前清点未跟踪文件**。大模型、固件镜像、录屏、数据库文件，
   一律先进 `.gitignore` 再 stash；已经进去的，靠 `stash drop` 才拿得出来，
   **`git rm --cached` 和 `.gitignore` 都追不回历史**。

## 一句话带走

**「仓库胖了」几乎永远不是「代码写多了」，是「某个不该进 git 的东西进来了」，
而且它进来的方式通常不是 commit，是 stash。**
