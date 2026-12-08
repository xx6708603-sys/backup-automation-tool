# backup-automation-tool

增量备份自动化工具：用 SHA-256 哈希比对只备份变化的文件，每次备份生成完整快照清单（manifest），并提供备份完整性校验、恢复演练报告、按天/周保留策略与结构化备份日志。零依赖，Python 3.11+，MIT 许可证。

## 使用场景

- 办公共享盘、工作站文件定期备份：每天跑一次增量备份，只有改过的文件被复制，备份窗口短、占用空间小。
- 小团队运维：给项目目录、配置目录、资料库做可核查的备份，每次备份后自动校验哈希，损坏或缺失立刻能发现。
- 定期恢复演练：把备份恢复到临时目录并逐文件校验，生成演练报告，证明备份真的能恢复，而不是备份完就没人管。
- 备份空间治理：按天/周保留份数生成清理计划，先 dry-run 看计划，确认后再执行删除。

## 功能

- 增量备份：扫描源目录计算每个文件的 SHA-256，与上一份 manifest 比对，只复制新增和变化的文件；manifest 始终记录完整快照，恢复时沿备份链解析每个文件的物理副本。
- 备份计划与保留策略：支持 dry-run 预览将复制什么；保留策略按「最近 N 天每天保留最新一份 + 最近 M 周每周保留最新一份 + 最新备份永远保留」生成保留/删除计划，默认 dry-run 不删任何东西。正式执行删除前，会先把保留备份引用的链上文件物化到其自身目录，保证删掉旧备份后保留的快照仍可完整恢复。
- 完整性校验：逐文件重新计算哈希与 manifest 复核，分别报告损坏（哈希不符）与缺失（找不到物理副本）的文件。
- 恢复演练：把指定备份恢复到临时目录，逐文件校验恢复结果，生成演练报告（可写 JSON 文件），并写入结构化日志。
- 备份日志：每次备份、保留清理、恢复演练都追加一行 JSON 到备份目录的 `backup_log.jsonl`，便于脚本读取与对账。

## 安装

需要 Python 3.11 或更高版本，无第三方依赖。

从源码直接运行：

```bash
PYTHONPATH=src python3 -m backup_automation backup --source ./office-files --dest ./backup-store
```

或安装为命令行工具：

```bash
pip install .
backup-automation backup --source ./office-files --dest ./backup-store
```

常用命令：

```bash
# 增量备份（加 --dry-run 只看计划不写入）
PYTHONPATH=src python3 -m backup_automation backup --source ./office-files --dest ./backup-store
# 列出备份
PYTHONPATH=src python3 -m backup_automation list --dest ./backup-store
# 校验最新备份完整性
PYTHONPATH=src python3 -m backup_automation verify --dest ./backup-store
# 恢复演练，并把报告写成 JSON
PYTHONPATH=src python3 -m backup_automation drill --dest ./backup-store --report drill-report.json
# 恢复到指定目录
PYTHONPATH=src python3 -m backup_automation restore --dest ./backup-store --target ./restored
# 保留策略计划（默认 dry-run，加 --apply 才真正删除）
PYTHONPATH=src python3 -m backup_automation retention --dest ./backup-store --keep-daily 7 --keep-weekly 4
# 查看结构化日志
PYTHONPATH=src python3 -m backup_automation log --dest ./backup-store
```

也可以在 Python 代码里调用：

```python
from pathlib import Path
from backup_automation import run_backup, verify_backup, run_restore_drill

result = run_backup(Path("./office-files"), Path("./backup-store"))
print(result.diff.added, result.diff.changed)
print(verify_backup(Path("./backup-store")).is_healthy)
print(run_restore_drill(Path("./backup-store")).success)
```

备份存储布局：

```text
backup-store/
  backup_log.jsonl
  backups/
    <backup-id>/
      manifest.json
      files/            # 本次实际复制的新增/变化文件（保持相对路径）
```

## 真实示例

运行仓库自带 demo（用临时目录建真实文件，依次做两次增量备份、一次 dry-run、校验、恢复演练和保留计划）：

```bash
PYTHONPATH=src python3 examples/demo.py
```

真实输出如下（可逐字复现）：

```text
backup 2026-01-01-001: total=4 copied=data/numbers.csv,docs/report.txt,notes.txt,old-draft.txt
backup 2026-01-02-001: added=data/budget.csv changed=docs/report.txt removed=old-draft.txt unchanged=data/numbers.csv,notes.txt
dry-run 2026-01-03-001: would_copy=none files_total=4
verify 2026-01-02-001: total=4 ok=4 corrupted=0 missing=0 healthy=True
drill 2026-01-02-001: restored=4 verified=4 success=True
retention keep_daily=1: keep=2026-01-02-001 delete=2026-01-01-001
log events: backup,backup,restore_drill
```

## 测试

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

测试覆盖扫描与 manifest、增量引擎、保留策略、校验与恢复、命令行，以及固定种子的随机对照测试：随机生成文件树并随机增删改，用独立暴力参考（直接对文件字节算哈希比对）验证增量判定；随机生成备份时间序列，用独立分组参考验证保留计划。全部测试使用真实临时文件系统。

## 限制

- 不做压缩与加密：备份文件以原样保存，需要保密或节省空间时请配合磁盘加密、压缩文件系统或外部工具。
- 不保留空目录、符号链接、文件权限与时间戳：只备份普通文件内容，符号链接会被跳过，恢复后不还原原权限与修改时间。
- 本地目录到本地目录：不直接对接云存储、对象存储或远程主机，可把备份目录放在已挂载的网盘、NAS 或同步目录中实现异地存放。
- 增量链依赖：未物化的旧备份被手动删除后，依赖它的较新快照中未变化文件会报缺失；请通过保留策略命令清理（它会先物化保留备份），不要手工删备份目录。
- 单机顺序执行：大文件与超大目录会按顺序逐个哈希与复制，没有并行加速；备份期间源文件被修改可能导致该文件哈希与复制内容不一致，校验会在下一次 verify 时报告。
- 不处理打开中的数据库等一致性快照问题：对数据库文件请先用数据库自身的导出/快照功能生成一致副本，再备份该副本。

## 变现对接

这个工具适合打包成办公自动化服务交付：

- 共享盘/工作站备份方案搭建：为小公司、律所、会计事务所、培训机构等按部门目录规划备份源与保留策略，部署定时任务（Windows 任务计划、cron、NAS 定时任务），交付「备份 + 每周校验」的固定配置，按台/按目录收费。
- 定期恢复演练报告订阅：每月自动跑一次恢复演练并生成报告，客户拿到「本月备份可恢复、校验通过文件数、异常清单」的证明材料，适合需要向管理层或审计方证明备份有效的团队，按月订阅收费。
- 备份健康巡检服务：定期跑 verify 并汇总 `backup_log.jsonl`，对损坏、缺失、长期未备份的目录出告警清单，作为运维托管服务的附加项。
- 资料库与项目归档服务：为结案项目、课程资料、设计稿库做带 manifest 的归档备份，交付可逐文件核验的归档包与恢复说明。

交付时建议把备份目录放在与源不同的物理设备（移动硬盘、NAS、云同步目录）上，并把恢复演练报告作为验收材料一起交付。

## 路线图

- 备份目标支持把备份目录同步到对象存储的适配层（先保持零依赖核心不变）。
- 文件级排除规则（按扩展名、目录名、大小过滤）与备份前钩子命令。
- 并行哈希与复制以缩短大目录备份窗口。
- 校验与演练结果的 HTML 报告输出，便于直接发给客户。
- 保留策略增加月保留份数与按总空间上限清理。

## FAQ

### 增量备份会不会漏掉改过的文件？

不会按修改时间猜测。每次备份都会重新计算每个文件的 SHA-256 并与上一份清单比对，只要内容变了，哪怕文件大小和修改时间看起来一样，也会被判定为变化并重新复制。反过来，内容没变的文件不会重复复制。

### 备份做完了，怎么知道它真的能恢复？

跑恢复演练：`drill` 命令会把备份恢复到一个临时目录，再逐文件校验恢复出的内容与清单哈希是否一致，并生成演练报告。报告里 success 为真、verified 数量等于文件总数，才说明这份备份当前确实可恢复。建议把演练设成每周或每月定时任务。

### 保留策略会不会把我需要的旧备份删掉？

默认不会删任何东西：`retention` 命令默认是 dry-run，只打印保留和删除计划。只有加了 `--apply` 才会真正删除，而且最新一份备份永远保留。正式删除前，工具还会先把保留备份依赖的文件复制齐，保证保留下来的快照删完之后仍能完整恢复。

### 文件被删了或者备份文件坏了，能看出来吗？

能。`verify` 会逐文件复核哈希，损坏（内容对不上）和缺失（物理副本找不到）会分开列出。源目录里删掉的文件会在下一次备份的 removed 列表中出现，且不会出现在新快照里，但旧快照里仍可恢复。

## 许可证

MIT，见 LICENSE。
