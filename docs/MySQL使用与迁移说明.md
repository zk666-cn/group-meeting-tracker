# MySQL使用与迁移说明

调整日期：2026年11月11日。依据：用户要求“用 MySQL 吧”。只调整数据存储技术及相关启动、备份和测试方式，首版业务规则不扩充。

## 1. 实际运行情况

项目现已实际连接 MySQL，不再使用 SQLite 办理业务。原来数据逐表、逐字段迁入新库并核对：3个账号、2场组会、6条受邀记录、1份汇报、1条点评、2个事项、2条事项处理记录、0条附件记录。

| 项目 | 当前配置 |
| --- | --- |
| 本机已有 MySQL | 5.7.17，原系统服务 MySQL57，端口3306，保持独立 |
| 项目 MySQL | 使用已安装的 mysqld 程序启动独立实例，仅监听127.0.0.1:3307 |
| 数据库 | groupmeet，InnoDB，utf8mb4_unicode_ci |
| 应用账号 | groupmeet_app，仅获 groupmeet 库的读写、建表和索引等权限 |
| 配置 | instance/mysql.json；密码本机随机生成，不写入源码或输出到日志 |
| 数据文件 | instance/mysql/data/，由 MySQL 管理，不能当作单个 SQLite 文件打开 |
| 附件 | instance/attachments/，仍经业务接口授权下载 |
| 旧数据 | instance/groupmeet.sqlite3，完整保留，应用只在明确迁移时只读打开它 |

## 2. 启动与停止

最方便的方式是双击根目录 `启动系统.cmd`，然后打开 `http://127.0.0.1:5000`。脚本会检查项目 MySQL、初始化缺少的表并保留业务记录，然后启动 Flask。网站账号和密码与迁移前相同。

也可以在 PowerShell 手动执行：

```powershell
cd D:\es\软工作业
python tools/setup_mysql.py
python tools/prepare_database.py
python run.py
```

网页程序按 Ctrl+C 停止。要停止项目 MySQL，先停止网页程序，再运行：

```powershell
python tools/setup_mysql.py --stop
```

停止脚本会先核对服务实际数据目录属于本项目才发送关闭请求。项目 MySQL 按需启动，未注册为开机自启服务。

本次已实际验证正常停止、重新启动及再次准备数据库，全部业务记录仍保留，原3306系统服务仍在运行。停止脚本兼容本机旧版 MySQL 返回中文目录时的编码差异。

检查当前连接实际类型和记录数量：

```powershell
python -m flask --app run db-status
```

输出 MySQL 版本、库名、端口和各表数量，不输出密码。

## 3. 在 MySQL Workbench 查看

新建连接，主机127.0.0.1，端口3307，用户groupmeet_app。密码从本机 `instance/mysql.json` 读取并自行填入 Workbench；选择 groupmeet 库，即可看到 users、meetings、invitations、reports、comments、tasks、task_updates、attachments 共8张业务表。

`instance/mysql-admin.json` 是项目独立实例的管理账号配置，用于初始化、测试库创建/清理和正常停机。网页业务使用普通应用账号。两份配置均被 `instance/` 忽略规则排除，不公开提交。

若希望使用已有3306服务，可参考根目录 mysql.example.json 填写 instance/mysql.json，并先由已有服务管理员创建 groupmeet 库及专用账号、授予对应库的权限。使用已有服务配置时，启动脚本不负责启动该系统服务。现有项目带 mysql-server.json 代表使用项目管理的3307实例；切换外部连接时应一并调整该启动方式，不能只更改端口而保留项目实例标记。

## 4. 迁移行为

本次已完成迁移，不需要重复导入。需要在一套新的空 MySQL 库迁移时：

```powershell
python -m flask --app run migrate-sqlite instance/groupmeet.sqlite3
```

迁移前停止网页程序。工具以只读方式打开原 SQLite，检查完整性与外键，按依赖顺序复制并保留原编号、密码哈希及记录归属，在同一 MySQL 事务中逐字段核对后提交。目标库有任何业务记录即拒绝导入；写入或核对失败则回滚。旧库不删除、不改写。附件仍沿用本机附件目录；若在其他电脑迁移，需要同时复制附件。

建表是 MySQL DDL，会隐式提交，不能与数据导入作为同一可回滚操作；失败时可能留下空表，但不应留下部分导入的业务数据。

## 5. 验证与备份

真实 MySQL 上19项测试全部通过：原有15项业务与算法测试，新增存储引擎及外键检查、迁移一致性与拒绝覆盖、迁移失败整体回滚、并发验收只能成功一次。原始结果位于 artifacts/mysql-test-results.txt。

测试使用独立随机命名数据库，执行完仅清理该次创建的测试库；不删除或清空 groupmeet。测试需要本项目的管理连接，用来创建测试库；若使用其他 MySQL，需要单独提供有测试库创建权限的管理配置。

备份时先停止网页程序，通过 Workbench 数据导出功能导出 groupmeet，再复制附件和本机配置。若选择直接复制 `instance/mysql/data` 原始目录，必须先正常关闭项目 MySQL，再整体复制；还原原始数据目录要使用兼容的 MySQL 版本。不要只复制运行中的部分数据文件。

## 6. 实现说明

连接使用 [PyMySQL官方连接与事务方式](https://pymysql.readthedocs.io/en/latest/user/examples.html)。业务 SQL 已改用 `%s` 参数绑定；事务使用 InnoDB 行锁，会议结束与汇报提交锁定同一组会，结果提交与验收锁定同一事项。DATE/DATETIME 由数据库适配层转换为现有页面需要的本地时间字符串。

本机5.7不执行 CHECK，当前实现使用真实外键、唯一索引、ENUM 和服务端业务校验，不把解析但不执行的 CHECK 当作约束保证。为兼容本机环境，本次按5.7.17实际验证；尚未把其他版本标记为已测。
