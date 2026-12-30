# speckit-ext-manual

**Version:** 0.2.0-dev

根据项目当前实际已实现的功能，自动生成或更新客户操作手册。

核心目标：让客户看得懂、照着就能操作。

## 使用方式

只保留一个主要入口，通过参数限定范围：

| 调用 | 用途 |
|---|---|
| `$speckit-ext-manual` | 自动识别项目；没有手册则生成，有手册则检查并更新 |
| `$speckit-ext-manual all` | 盘点整个系统并生成/更新全部模块手册 |
| `$speckit-ext-manual module=订单管理` | 生成/更新指定模块 |
| `$speckit-ext-manual feature=订单导出` | 生成/更新指定功能 |
| `$speckit-ext-manual spec=023-order-export` | 以 Spec 限定范围，并核实实际实现 |
| `$speckit-ext-manual module=订单管理 lang=en` | 指定手册语言 |

默认语言为中文，默认格式为 Markdown。

## 输出目录

默认写入项目的 `docs/manuals/`：

~~~text
docs/manuals/
├── README.md                 # 手册首页与目录
├── modules/                  # 按业务模块组织
│   ├── 订单管理.md
│   └── 用户管理.md
├── assets/                   # 实际系统截图
└── _internal/
    └── 功能现状盘点.md       # 内部分析，不作为客户交付内容
~~~

小型项目可以只生成一个 Markdown 文件。已有手册优先沿用原目录和组织方式。

## 生成依据

按当前项目实际情况检查：

1. 前端菜单、路由、页面、字段、按钮。
2. 后端接口、业务服务、校验规则及权限控制。
3. Spec Kit 规格和验收要求。
4. 相关测试用例和已有测试结果。
5. 可访问的非生产运行环境。

功能状态分为：

- **IMPLEMENTED**：已实现。
- **PARTIAL**：部分实现。
- **PLANNED**：只有需求或规格，尚未实现。
- **REMOVED**：当前版本已移除。

客户手册只描述已实现功能。部分实现只描述边界明确且确实可用的部分。未实现和无法确认的内容进入内部盘点报告。

## 手册内容

根据模块实际情况生成：

- 功能用途
- 适用角色和前置条件
- 菜单入口
- 操作步骤
- 字段填写说明
- 按钮及操作结果
- 业务规则和限制
- 异常处理及常见问题
- 真实页面截图

## 更新原则

- 自动识别新增、修改和已下线的用户功能。
- 只更新受影响的手册内容。
- 保留未变化章节和人工编写内容。
- 无法确认是否下线的功能保留原文并列入待确认事项。
- 不自动修改业务代码，不自动提交 Git。

## 截图与文档格式

优先复用项目现有浏览器自动化能力。只有在可访问且获准使用的非生产环境中才执行真实页面操作和截图。

Markdown 是维护源。用户需要 Word 或 PDF 时，使用项目已有转换工具生成；缺少工具时保留 Markdown 并报告依赖。

## 安装与升级

支持 Codex、Antigravity 和 Grok Build。Claude Code 调用会在读取项目和生成手册前停止。安装或升级请指定 `master` 分支。

~~~powershell
# 全局安装或升级
npx skills add https://github.com/xxuchen/dylanc-coding-skills/tree/master --skill speckit-ext-manual -g -a codex antigravity
~~~

项目级安装使用安装器支持的项目范围参数。不同 Agent 客户端应通过各自的 Skill 选择/调用机制使用；不假设所有客户端都支持相同快捷命令。

## 从旧版升级

旧版预览曾使用 `.specify/manual/config.json`、章节注册表、内部证据目录和 Spec Kit Extension。0.2.0-dev 已移除这些运行机制：

- 新版不读取旧版配置、证据 JSON 或章节注册表。
- 已有 `docs/manuals/` Markdown 手册会被读取并作为更新基础。
- 旧项目中的 `.specify/manual/` 文件会原样保留；Skill 不会自动迁移或删除。
- 如果项目以前安装过 manual Extension/Hook，需要单独检查并停用旧配置；新版不安装或触发 Hook。
- speckit-ext-test 不再自动衔接手册生成；需要手册时单独调用 speckit-ext-manual。

## 能力边界

本 Skill 聚焦操作手册生成与更新，不负责：

- 自动执行完整功能测试或替代 speckit-ext-test。
- 自动触发 Spec Kit Hook、CI/CD 或 Git 提交。
- 自动部署手册网站或向客户发送文件。
- 将未实现的需求写成已上线功能。
