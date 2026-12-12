# 课题组会议管理与事项跟进系统

Vue 3 + Flask + MySQL，本机运行。支持组会安排与30分钟排期、汇报/PPT、点评与事项验收、请假出勤、历史回查、固定周会与汇报轮值、学生与指导关系管理、科研成果和站内通知。

此仓库仅保留可运行系统及必要源码，课程文档和开发测试材料另行保存。已包含前端构建文件，日常使用不需要安装Node。

## 首次启动（Windows）

需要Python 3.11和已安装的MySQL服务端程序。自动启动脚本按本机MySQL 5.7验证，不附带MySQL安装包。

下载仓库后，在项目根目录打开PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/setup_mysql.py
.\.venv\Scripts\python.exe tools/prepare_database.py
.\.venv\Scripts\python.exe run.py
```

浏览器打开 http://127.0.0.1:5000 。首次为空库，从“导师注册”建立课题组和大导师，之后导入学生。学生账号默认为学号，初始密码123456；教师小导师使用大导师邀请码注册。

MySQL程序未安装在默认位置时，在运行setup_mysql.py前指定实际文件路径：

```powershell
$env:GROUPMEET_MYSQLD = '你的MySQL安装目录\bin\mysqld.exe'
```

脚本在3307启动项目自有MySQL实例，配置及数据保存于instance；它不会自动安装MySQL。若3307已被占用，先核对实例，不要重复初始化。

已有可用MySQL时，也可自行创建utf8mb4数据库及具备建表/增量更新、读写权限的项目账号，将mysql.example.json复制为instance/mysql.json并填写真实连接配置，再执行prepare_database.py和run.py。该方式的正式系统不要求运行setup_mysql.py；下述模拟启动方式使用项目自动初始化的管理配置。

## 日常使用与演示

首次配置后，可双击“启动系统.cmd”。停止网页在启动窗口按Ctrl+C，或在PyCharm点停止。已有实例更新后按原入口重启，启动时自动补齐数据结构。

| 入口 | 启动文件 | 地址 |
|---|---|---|
| 正式系统 | 启动系统.cmd | http://127.0.0.1:5000 |
| 空白模拟 | 启动模拟测试.cmd | http://127.0.0.1:5010/login |
| 孔子半年样例 | 启动孔子课题组模拟.cmd | http://127.0.0.1:5030/login |

孔子模拟首次自动生成48人虚构样例；后续启动复用数据。统一登录页按身份自动进入对应测试端口，可同时测试大导师、小导师、博士及普通学生。教师示例账号kongzi、yanhui等，密码Demo12345!；学生账号和完整演示账号表在模拟控制台，初始密码123456。

模拟重置会清空该模拟库及附件；日常重启不会重置。正式库和各模拟库相互独立。停止所有使用数据库的网页后，可执行以下命令停止项目自有MySQL：

```powershell
.\.venv\Scripts\python.exe tools/setup_mysql.py --stop
```

数据库配置、密钥和附件保存在instance，不包含在仓库中；对方运行时会建立自己的数据。备份时需同时保存数据库与对应附件。

## 组会使用入口

在组会安排和跟进事项中点选状态标签筛选记录。会前提交空闲时间后可展开修改。会中记录人可统一保存出勤、纪要和现场照片，导师可从会务页查看汇报学生的上次进展。会后学生提交结果，由导师验收。

通知中心可删除个人消息。仅模拟环境开放单场组会删除，大导师可以清理任意场次，其他有组织权限的成员只能删除自己发布的组会或自己发起的未发布排期。确认前请核对关联材料和事项。

教师可在发布页设置固定周会。系统运行时检查发布时点及必到人员冲突。汇报人从通知或组会详情确认安排，负责人可以调整议程、轮空或换地点。记录人可代录意见，经教师确认后生成正式事项，结果在原事项中提交和验收，提交时也可选关联本人已提交的后续汇报。

## 修改程序

- 后端：groupmeet；启动入口：run.py；建表：groupmeet/schema.sql。
- 前端：frontend/src。修改后在frontend目录执行npm ci、npm run build。
- Node版本范围见frontend/package.json；构建产物位于groupmeet/static/vue。
- PyCharm解释器选择.venv/Scripts/python.exe，工作目录为项目根目录。

本项目当前为本机系统，GitHub仓库链接不是可直接登录的在线网站。
