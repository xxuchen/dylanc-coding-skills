# FR-001～FR-170 逐项对照（开发预览）

**当前不是正式验收通过报告。** C=代码/配置已编写，A=Agent 流程已定义，P=部分覆盖/缺项。170 项最终端到端验收状态均为未完成；已有单元测试只验证具体机制，不代替对应功能在真实客户端和真实业务项目的验收。不得将 C/A 解释为 PASS。

| 编号 | 原始需求 | 当前覆盖 | 依据与剩余验证 |
|---|---|---|---|
| FR-001 | 支持项目级 Skill 初始化 | 代码/配置已编写，待最终验收 | manual.py init；test_init_idempotent |
| FR-002 | 自动检查所需工具及安装状态，明确已安装、未安装、不可用的工具 | 代码/配置已编写，待最终验收 | manual.py inventory：版本命令、返回码、超时、Playwright Chromium 启动检查；仍需真实客户端环境验证 |
| FR-003 | 自动识别项目技术栈、启动方式、访问地址 | Agent 流程已定义，待实际运行 | workflow Setup and discovery；需真实项目验证 |
| FR-004 | 自动识别项目已有操作手册 | Agent 流程已定义，待实际运行 | workflow Setup and discovery；需实际文档发现 |
| FR-005 | 初始化手册目录、配置文件、文档模板和索引 | 代码/配置已编写，待最终验收 | manual.py init：config、registry、templates |
| FR-006 | 支持已有操作手册导入 | 代码/配置已编写，待最终验收 | import_manual.py + manual_assets.py：本地图片、DOCX媒体、可用 pdfimages 提取候选；审核哈希后图片与章节事务入库；复杂 PDF/OCR 需审核重建，真实格式回归待验 |
| FR-007 | 支持自定义客户交付文档模板 | 代码/配置已编写，待最终验收 | delivery_templates.py：审核并哈希绑定 Word reference_doc、HTML/CSS、PDF LaTeX 模板配置；完整视觉排版待渲染验收 |
| FR-008 | 自动识别当前 Spec 及本次开发范围 | Agent 流程已定义，待实际运行 | SKILL.md Execution 1；需实际 Spec 解析 |
| FR-009 | 自动识别本次新增、修改、删除的功能 | Agent 流程已定义，待实际运行 | workflow Setup and discovery；需 Git 变更样例 |
| FR-010 | 自动识别受影响的业务模块、菜单、页面、字段、按钮 | Agent 流程已定义，待实际运行 | workflow 影响清单；需真实路由、页面和字段分析 |
| FR-011 | 自动识别受影响的业务流程和操作步骤 | Agent 流程已定义，待实际运行 | workflow 影响清单；需真实流程样例 |
| FR-012 | 自动识别受影响的用户角色及操作权限 | Agent 流程已定义，待实际运行 | workflow 角色权限分析；需角色验证 |
| FR-013 | 自动定位受影响的已有手册及章节 | Agent 流程已定义，待实际运行 | registry + workflow 定位；需实际变更 |
| FR-014 | 自动判断本次变更是否需要更新操作手册 | Agent 流程已定义，待实际运行 | SKILL.md generate/update/skip；需无影响样例 |
| FR-015 | 支持指定 Spec、业务模块或功能生成手册 | Agent 流程已定义，待实际运行 | SKILL.md 参数分发；需客户端调用 |
| FR-016 | 支持无 Spec 的存量项目生成操作手册 | Agent 流程已定义，待实际运行 | SKILL.md legacy；需无 Spec 项目验证 |
| FR-017 | 支持输出手册变更影响分析清单 | Agent 流程已定义，待实际运行 | workflow impact.json；需真实 Agent 输出 |
| FR-018 | 支持新增业务模块操作手册生成 | Agent 流程已定义，待实际运行 | SKILL.md generate + apply；需真实生成 |
| FR-019 | 支持单个功能操作手册生成 | Agent 流程已定义，待实际运行 | SKILL.md generate + apply；需单功能样例 |
| FR-020 | 支持整个系统操作手册生成 | Agent 流程已定义，待实际运行 | SKILL.md generate all；需完整系统样例 |
| FR-021 | 支持跨模块完整业务流程操作手册生成 | Agent 流程已定义，待实际运行 | workflow cross-module；需多模块流程 |
| FR-022 | 支持根据不同用户角色生成操作手册 | Agent 流程已定义，待实际运行 | registry role + workflow；需多角色实际生成 |
| FR-023 | 自动生成功能介绍及业务用途 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需实际内容审核 |
| FR-024 | 自动生成操作前置条件及权限要求 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需权限验证 |
| FR-025 | 自动生成菜单访问路径 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需菜单验证 |
| FR-026 | 自动生成完整操作步骤 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需执行步骤验证 |
| FR-027 | 自动生成页面字段及填写要求说明 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需字段对照 |
| FR-028 | 自动生成按钮及操作项说明 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需按钮对照 |
| FR-029 | 自动生成业务规则及操作限制说明 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需业务规则验证 |
| FR-030 | 自动生成操作结果及状态说明 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需状态断言 |
| FR-031 | 自动生成异常处理及常见问题说明 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需异常场景 |
| FR-032 | 自动生成操作注意事项 | Agent 流程已定义，待实际运行 | workflow Source and chapters；需注意事项审核 |
| FR-033 | 自动生成手册目录及章节编号 | 代码/配置已编写，待最终验收 | combined_source 编号目录、章节标题；修复真实 Pandoc 标题分隔问题，等待回归结果 |
| FR-034 | 支持中英文及其他指定语言的手册生成 | Agent 流程已定义，待实际运行 | registry lang + workflow；需多语言输出审核 |
| FR-035 | 支持已有操作手册增量更新 | 代码/配置已编写，待最终验收 | manual.py apply(update)；test_update_preserves_other_chapter |
| FR-036 | 支持新增功能章节 | 代码/配置已编写，待最终验收 | manual.py apply(add)；test_add_select_and_duplicate_rejected |
| FR-037 | 支持修改已有功能章节 | 代码/配置已编写，待最终验收 | manual.py apply(update)；test_update_preserves_other_chapter |
| FR-038 | 支持删除已下线功能章节 | 代码/配置已编写，待最终验收 | manual.py apply(remove)；test_removal_requires_approval |
| FR-039 | 支持功能重命名及章节迁移 | 代码/配置已编写，待最终验收 | maintenance.py migrate：保留稳定 ID、逻辑模块/标题迁移、旧锚点保护；新增测试，待 CI 和真实项目验证 |
| FR-040 | 支持业务流程变更后的完整操作步骤更新 | Agent 流程已定义，待实际运行 | workflow 影响分析与真实流程重跑 |
| FR-041 | 支持菜单、页面、字段、按钮变更后的说明更新 | Agent 流程已定义，待实际运行 | workflow 影响分析与真实 UI 验证 |
| FR-042 | 支持用户角色及权限变更后的说明更新 | Agent 流程已定义，待实际运行 | workflow 角色权限变更验证 |
| FR-043 | 支持跨模块关联章节同步更新 | Agent 流程已定义，待实际运行 | workflow related chapter；需实际跨模块案例 |
| FR-044 | 支持受影响截图的重新生成与替换 | Agent 流程已定义，待实际运行 | capture.py + workflow 重新捕获与替换；需实际更新 |
| FR-045 | 自动维护目录、章节编号及内部引用 | 代码/配置已编写，待最终验收 | combined_source 选区锚点及内部引用；维护迁移保留旧锚点；Pandoc 修复待回归 |
| FR-046 | 保留未受影响的章节和截图 | 代码/配置已编写，待最终验收 | manual.py apply 仅写变更章节；test_update_preserves_other_chapter |
| FR-047 | 保留人工编写及人工修订的内容 | 代码/配置已编写，待最终验收 | manual.py human_blocks：显式人工内容逐字保护、删除需额外批准；未标记人工编辑仍须差异审核；新增测试待 CI |
| FR-048 | 支持纯技术重构等无客户操作影响的变更自动跳过 | Agent 流程已定义，待实际运行 | SKILL.md 自动跳过；需纯技术重构对照 |
| FR-049 | 支持手册更新前后差异对比 | 代码/配置已编写，待最终验收 | manual.py diff；Git HEAD 变更统计，Agent 可查看完整差异 |
| FR-050 | 支持无法明确更新范围时输出待确认事项 | Agent 流程已定义，待实际运行 | SKILL.md ambiguous => BLOCKED；需真实歧义案例 |
| FR-051 | 支持自动启动或连接项目运行环境 | Agent 流程已定义，待实际运行 | workflow Real walkthrough；复用项目启动脚本，capture 不负责启动 |
| FR-052 | 支持自动登录系统 | 代码/配置已编写，待最终验收 | capture.py fill_env/click；登录流程由实际计划提供 |
| FR-053 | 支持不同角色账号登录及操作 | 代码/配置已编写，待最终验收 | capture.py role/locale；需真实多账号验证 |
| FR-054 | 支持自动准备手册演示所需的业务数据 | Agent 流程已定义，待实际运行 | workflow unique demonstration records；需项目数据准备 |
| FR-055 | 支持自动执行真实业务操作流程 | 代码/配置已编写，待最终验收 | capture.py goto/click/fill/select/assert；browser_fixture.py |
| FR-056 | 支持自动截取真实系统页面 | 代码/配置已编写，待最终验收 | capture.py screenshot；browser_fixture.py |
| FR-057 | 支持截取弹窗、表单、列表、详情及操作结果 | 代码/配置已编写，待最终验收 | capture.py locator/page screenshot；需各种页面实测 |
| FR-058 | 支持完整页面及指定区域截图 | 代码/配置已编写，待最终验收 | capture.py full_page/locator screenshot；需区域实测 |
| FR-059 | 支持截图中的操作区域、按钮、字段标注 | 代码/配置已编写，待最终验收 | annotate.py 矩形标注；需实际图像测试 |
| FR-060 | 支持截图中的操作步骤序号标注 | 代码/配置已编写，待最终验收 | annotate.py 编号；需实际图像测试 |
| FR-061 | 支持截图中敏感信息的自动脱敏 | 代码/配置已编写，待最终验收 | capture.py：敏感 DOM、账号输入、mask_selectors、mask_text_patterns 自动遮罩；必须检查实际截图，复杂图像PII需 Agent；新增真实浏览器回归待验 |
| FR-062 | 支持统一截图分辨率及显示规格 | 代码/配置已编写，待最终验收 | capture.py viewport；需不同规格实测 |
| FR-063 | 支持截图自动命名及归档 | 代码/配置已编写，待最终验收 | capture.py run_id/step_id.png |
| FR-064 | 支持截图与操作步骤自动匹配 | 代码/配置已编写，待最终验收 | capture.json step 与 screenshot SHA |
| FR-065 | 支持复用自动化测试产生的有效截图 | Agent 流程已定义，待实际运行 | test_evidence.py 索引已通过的浏览器截图及原始哈希、场景、Trace；仍需角色、语言、隐私和实际手册复用验证 |
| FR-066 | 支持失效截图识别与清理 | 代码/配置已编写，待最终验收 | manual.py orphan-assets/prune-assets：全量引用检查、哈希及审核清单、可恢复隔离；新增 test_orphan_asset_quarantine，待 CI |
| FR-067 | 支持手动提供或替换截图 | Agent 流程已定义，待实际运行 | workflow 手动提供并审核；需资产导入案例 |
| FR-068 | 支持清理本次生成的临时演示数据 | Agent 流程已定义，待实际运行 | workflow 仅清理本次数据；需真实数据清理验证 |
| FR-069 | 校验手册与 Spec 需求的一致性 | Agent 流程已定义，待实际运行 | workflow Verification；需 Spec 对照 |
| FR-070 | 校验手册与实际系统功能的一致性 | Agent 流程已定义，待实际运行 | workflow Verification；需运行系统对照 |
| FR-071 | 校验操作步骤的真实性及可执行性 | Agent 流程已定义，待实际运行 | capture.py + workflow replay；需完整手册步骤回放 |
| FR-072 | 校验菜单名称及访问路径的准确性 | Agent 流程已定义，待实际运行 | workflow Verification；需真实菜单对照 |
| FR-073 | 校验页面字段、按钮及提示信息的准确性 | Agent 流程已定义，待实际运行 | workflow Verification；需字段按钮对照 |
| FR-074 | 校验业务规则及操作限制的准确性 | Agent 流程已定义，待实际运行 | workflow Verification；需业务规则断言 |
| FR-075 | 校验用户角色及操作权限的准确性 | Agent 流程已定义，待实际运行 | workflow Verification；需不同权限账号 |
| FR-076 | 校验截图与当前系统页面的一致性 | Agent 流程已定义，待实际运行 | workflow Verification + asset_hashes；需视觉对照 |
| FR-077 | 校验截图与文字说明的一致性 | Agent 流程已定义，待实际运行 | workflow Verification；需截图与文字人工/Agent 校验 |
| FR-078 | 校验功能覆盖的完整性 | Agent 流程已定义，待实际运行 | workflow 独立功能清单；需完整覆盖证据 |
| FR-079 | 校验文档结构及章节完整性 | 代码/配置已编写，待最终验收 | manual.py inspect：标题、唯一显式锚点、可配置 required_sections、链接与结构；语义内容完整性仍需 Agent |
| FR-080 | 校验图片、链接及章节引用的有效性 | 代码/配置已编写，待最终验收 | render_checks.py 新增Pandoc源链接/图片清单、HTML精确内部目标、Word/PDF结构/外链/数量检查及栅格解码；delivery_review.py 要求实际渲染逐项审核及成果哈希；Word/PDF内部目标精确比对仍需审核者，新增回归待CI |
| FR-081 | 校验文档中的敏感信息、内部地址及凭据泄露问题 | 代码/配置已编写，待最终验收 | 原凭据/内网规则及 sensitive_patterns 自定义规则，日志只记录规则 ID；Agent 执行业务隐私语义审核；待真实业务验收 |
| FR-082 | 校验客户操作语言的准确性、易读性及统一性 | Agent 流程已定义，待实际运行 | workflow 客户语言审校；需实际文本评审 |
| FR-083 | 支持自动修复可明确定位的文档问题 | Agent 流程已定义，待实际运行 | workflow 明确问题修复；需实际修复用例 |
| FR-084 | 支持输出手册质量验证报告 | 代码/配置已编写，待最终验收 | manual.py report：逐章节状态、问题、快照及内部 Markdown/JSON 报告；新增 test_quality_report_is_internal，待 CI 和真实项目验证 |
| FR-085 | 支持通过、失败、部分通过、无法验证等状态标识 | 代码/配置已编写，待最终验收 | manual.py report：独立 semantic_status PASS/FAIL/PARTIAL/BLOCKED，操作映射不完整不得语义PASS；待新 CI 和真实独立审核 |
| FR-086 | 禁止将未经实际验证的操作内容标记为已验证 | 代码/配置已编写，待最终验收 | native_capture.py 支持独立非Web显式真实命令及新生成JUnit证据；operation_review.py 校验快照、角色/语言、目标、预期唯一通过用例及实际断言审核，Web门禁不变；真实业务与新增CI待验 |
| FR-087 | 支持手册人工审核及确认 | 代码/配置已编写，待最终验收 | require_human_review 配置及证据字段；需真实审批测试 |
| FR-088 | 支持按业务模块管理操作手册 | 代码/配置已编写，待最终验收 | registry module + select |
| FR-089 | 支持按业务功能管理手册章节 | 代码/配置已编写，待最终验收 | 稳定 chapter ID 和独立 Markdown |
| FR-090 | 支持按用户角色管理操作手册 | 代码/配置已编写，待最终验收 | registry role + select |
| FR-091 | 支持手册及功能章节的唯一标识 | 代码/配置已编写，待最终验收 | ID 格式及唯一性；test_add_select_and_duplicate_rejected |
| FR-092 | 支持手册与 Spec 的关联管理 | 代码/配置已编写，待最终验收 | registry specs |
| FR-093 | 支持手册与系统功能、菜单、页面的关联管理 | 代码/配置已编写，待最终验收 | registry routes；菜单字段由正文与 Agent 维护 |
| FR-094 | 支持手册与截图的关联管理 | 代码/配置已编写，待最终验收 | Markdown assets + capture.json + asset_hashes |
| FR-095 | 支持手册版本管理 | 代码/配置已编写，待最终验收 | registry version/history |
| FR-096 | 支持手册与系统发布版本关联 | 代码/配置已编写，待最终验收 | registry release |
| FR-097 | 支持手册与代码提交版本关联 | 代码/配置已编写，待最终验收 | registry code_ref、manual snapshot；test-backed 模式先绑定 v0.4 完整 Git 快照，再验证专用手册目录之外的 Git 投影 |
| FR-098 | 支持历史版本查询、比较与恢复 | 代码/配置已编写，待最终验收 | maintenance.py + manual_assets.py 审核恢复历史栅格图片和 TXT/CSV/JSON/PDF 附件，内容哈希独立归档，保留共享当前资源；不支持可执行文件及任意格式，受保护内容需审核；新增测试待CI |
| FR-099 | 支持手册变更记录自动生成 | 代码/配置已编写，待最终验收 | manual.py apply history 自动追加 |
| FR-100 | 支持手册索引自动维护 | 代码/配置已编写，待最终验收 | manual.py apply registry 原子写入 |
| FR-101 | 支持重复章节、失效章节及孤立资源识别 | 代码/配置已编写，待最终验收 | quality.py audit-assets：规范化精确重复、缺少关联、未注册章节及原孤立资源检查；Agent 根据实际功能清单识别语义重复和退役；待真实系统 |
| FR-102 | 支持 Markdown 手册维护源的统一管理 | 代码/配置已编写，待最终验收 | docs/manuals/chapters Markdown 维护源 |
| FR-103 | 支持 Markdown 格式输出 | 代码/配置已编写，待最终验收 | manual.py export md |
| FR-104 | 支持 Word（DOCX）格式输出 | 代码/配置已编写，待最终验收 | manual.py export docx via Pandoc；实际转换待验 |
| FR-105 | 支持 PDF 格式输出 | 代码/配置已编写，待最终验收 | manual.py export pdf via configured engine；实际转换待验 |
| FR-106 | 支持 HTML 格式输出 | 代码/配置已编写，待最终验收 | manual.py export html via Pandoc；实际转换待验 |
| FR-107 | 支持在线操作手册网站生成 | 代码/配置已编写，待最终验收 | manual.py export --format site：生成可独立部署的 index.html；Pandoc 真实渲染测试待 CI，不自动发布 |
| FR-108 | 支持单功能、单模块手册独立导出 | 代码/配置已编写，待最终验收 | manual.py export --id/--module |
| FR-109 | 支持多个模块合并导出 | 代码/配置已编写，待最终验收 | manual.py 多次 --id 合并跨模块选择 |
| FR-110 | 支持完整系统操作手册导出 | 代码/配置已编写，待最终验收 | manual.py export 默认选择全部 |
| FR-111 | 支持指定用户角色手册导出 | 代码/配置已编写，待最终验收 | manual.py export --role |
| FR-112 | 支持指定语言手册导出 | 代码/配置已编写，待最终验收 | manual.py export --lang |
| FR-113 | 支持自定义封面、Logo、字体及配色 | 代码/配置已编写，待最终验收 | 模板配置 + layout.py：Word封面分页、PDF titlepage、Logo/字体/CSS/reference_doc/LaTeX配置；实际客户样式及视觉验收待完成 |
| FR-114 | 支持自定义页眉、页脚、水印及页码 | 代码/配置已编写，待最终验收 | layout.py 新增Word VML文字水印、共享页眉页脚去重；已有Word PAGE域及PDF fancyhdr/draftwatermark；delivery_review.py 要求实际渲染的页面元素审核，真实客户模板/Word渲染待验 |
| FR-115 | 支持自动生成文档版本信息及修订记录 | 代码/配置已编写，待最终验收 | manual.py revisions：客户版功能/版本/发布信息及修订记录，排除内部变更原因；待真实渲染 |
| FR-116 | 支持图文混排及图片自动排版 | 代码/配置已编写，待最终验收 | layout.py fit_images 使用Pillow按最大宽高等比缩放、不放大小图、保留明确审核尺寸；Word封面分页控制及实际Word/PDF测试待CI、复杂排版待视觉审核 |
| FR-117 | 支持可跳转目录及章节索引 | 代码/配置已编写，待最终验收 | Markdown 跳转及 Pandoc 显式 ID；真实导出曾发现标题解析错误，已修复，待 CI 复验 |
| FR-118 | 支持本次功能变更说明生成 | Agent 流程已定义，待实际运行 | workflow reviewed impact/change notes；需客户版变更说明样例 |
| FR-119 | 支持客户交付文件自动打包 | 代码/配置已编写，待最终验收 | manual.py export --package |
| FR-120 | 支持客户交付文档与内部验证报告分离 | 代码/配置已编写，待最终验收 | dist 与 .specify/manual 内部证据分离 |
| FR-121 | 支持独立 Skill 调用 | Agent 流程已定义，待实际运行 | 标准 SKILL.md；需真实客户端调用 |
| FR-122 | 支持 Spec Kit Extension 集成 | 代码/配置已编写，待最终验收 | extensions/manual/extension.yml、deliver.md；需 Specify 安装验证 |
| FR-123 | 支持 Spec Kit Hook 自动触发 | 代码/配置已编写，待最终验收 | extension.yml after_implement 默认 opt-in；只读已有测试 PASS，禁止隐式调用测试；真实 Hook 验证待完成 |
| FR-124 | 支持功能开发及测试完成后自动执行 | Agent 流程已定义，待实际运行 | post_test.py opt-in 精确PASS绑定、重复及中断保护、审核结果记录；配套测试Skill PR #2 的显式验收后继续指令；真实三客户端自动衔接仍待验 |
| FR-125 | 支持读取 spec.md、plan.md、tasks.md 等规格成果物 | Agent 流程已定义，待实际运行 | SKILL.md Execution 1 读取规格成果物 |
| FR-126 | 支持读取代码及本次 Git 变更内容 | Agent 流程已定义，待实际运行 | SKILL.md Execution 1 Git 变更分析 |
| FR-127 | 支持读取 speckit-ext-test 的测试结果及验证成果物 | 代码/配置已编写，待最终验收 | test_evidence.py 读取 v0.4 gate/freeze/plan/设计审核、原生测试证据、浏览器截图候选；新联合 CI 待运行 |
| FR-128 | 支持自动判断生成、更新或跳过手册 | Agent 流程已定义，待实际运行 | SKILL.md no command 生成/更新/跳过 |
| FR-129 | 支持与 speckit-ext-git-finish 配套使用 | Agent 流程已定义，待实际运行 | deliver.md handoff Git finish；需串联实测 |
| FR-130 | 支持手册成果物随功能代码统一提交 | Agent 流程已定义，待实际运行 | workflow Git finish 随代码提交；需实际分支验证 |
| FR-131 | 支持 CI/CD 流程调用 | 代码/配置已编写，待最终验收 | CLI 及 .github/workflows/manual-skill.yml；业务 CI 集成待验 |
| FR-132 | 支持手册交付质量门禁配置 | 代码/配置已编写，待最终验收 | manual.py 支持原质量门禁及 require_test_binding、--test-run/--test-target；绑定漂移和错误范围阻断；联合 CI 待运行 |
| FR-133 | 支持项目级自动触发开关配置 | 代码/配置已编写，待最终验收 | config auto + deliver.md |
| FR-134 | 支持指定 Spec 启用或禁用手册生成 | 代码/配置已编写，待最终验收 | config excluded_specs + deliver.md；需真实 Hook 测试 |
| FR-135 | init：初始化及环境检查 | 代码/配置已编写，待最终验收 | SKILL.md init + manual.py init |
| FR-136 | 默认命令：自动判断并执行手册生成或更新 | Agent 流程已定义，待实际运行 | SKILL.md no command 自动分析 |
| FR-137 | generate：生成操作手册 | Agent 流程已定义，待实际运行 | SKILL.md generate |
| FR-138 | update：增量更新操作手册 | Agent 流程已定义，待实际运行 | SKILL.md update |
| FR-139 | rebuild：全量重建操作手册 | Agent 流程已定义，待实际运行 | SKILL.md rebuild |
| FR-140 | check：执行手册质量验证 | 代码/配置已编写，待最终验收 | manual.py check + SKILL.md 语义审核 |
| FR-141 | export：导出客户交付文档 | 代码/配置已编写，待最终验收 | manual.py export |
| FR-142 | import：导入已有操作手册 | 代码/配置已编写，待最终验收 | import_manual.py --commit-plan 支持 approved_images、image_privacy_reviewed 与审核图片和章节原子入库；真实 DOCX/PDF 导入待验 |
| FR-143 | status：查看手册覆盖情况及维护状态 | 代码/配置已编写，待最终验收 | manual.py status；实际功能覆盖率还需 Agent inventory |
| FR-144 | diff：查看手册变更差异 | 代码/配置已编写，待最终验收 | manual.py diff |
| FR-145 | help：查看命令及使用说明 | Agent 流程已定义，待实际运行 | SKILL.md help；需客户端实测 |
| FR-146 | 支持项目级配置及全局默认配置 | 代码/配置已编写，待最终验收 | manual.py 全局及项目 config 合并 |
| FR-147 | 支持指定手册存储目录及交付目录 | 代码/配置已编写，待最终验收 | config root/dist 路径 |
| FR-148 | 支持指定手册语言及输出格式 | 代码/配置已编写，待最终验收 | 配置 language、formats、export_languages，命令 --lang/--format，Agent 生成与审查翻译；实际多语言运行待验 |
| FR-149 | 支持配置客户文档模板 | 代码/配置已编写，待最终验收 | template_profile/template_profiles 配置支持分格式客户模板、元数据、logo及文件哈希；实际模板呈现待验 |
| FR-150 | 支持配置系统访问地址及登录账号 | 代码/配置已编写，待最终验收 | manual.py runtime 配置；capture.py base_url、按角色账号环境变量及 fill_account；browser_fixture 更新，待 CI 和实际登录 |
| FR-151 | 支持复用项目开发环境及测试配置 | Agent 流程已定义，待实际运行 | capture.resolve_base 只读复用 v2 development/isolated frontend_url；启动及演示数据由 Agent 按已审核开发环境操作，真实项目待验证 |
| FR-152 | 支持配置截图规格及脱敏规则 | 代码/配置已编写，待最终验收 | 配置 viewport/mask_selectors，capture.py 自动基线掩码及每步显式掩码；真实图像隐私审核待验 |
| FR-153 | 支持配置手册生成范围及排除范围 | 代码/配置已编写，待最终验收 | manual.py in_scope/select/apply：模块、角色、语言、Spec 范围同时约束写入与交付；显式越界阻断；新增测试待 CI |
| FR-154 | 支持配置人工审核要求 | 代码/配置已编写，待最终验收 | require_human_review |
| FR-155 | 支持运行失败后的重试及断点续作 | 代码/配置已编写，待最终验收 | workflow_run.py 七阶段检查点、输入/配置/完成产物哈希、审核重试和副作用对账；结合章节/格式续作，Agent驱动，不盲目重放浏览器；真实客户端验收待完成 |
| FR-156 | 支持重复执行，避免重复生成章节及资源 | 代码/配置已编写，待最终验收 | manual.py 不变 update 返回 NO_CHANGES，不重复写历史；重复 add 拒绝；新增 test_repeat_update_is_noop，待 CI |
| FR-157 | 支持运行过程日志及执行结果记录 | 代码/配置已编写，待最终验收 | workflow_run.py + runlog.py 统一SPECKIT_MANUAL_RUN_ID、阶段、时间、尝试、状态和产物哈希索引，核心命令日志脱敏；真实端到端流程待验 |
| FR-158 | 支持执行异常时保护原有手册 | 代码/配置已编写，待最终验收 | apply 预检查、hash、防并发、异常回滚；进程崩溃恢复待验 |
| FR-159 | 支持部分功能生成失败时保留已完成成果 | Agent 流程已定义，待实际运行 | workflow 按章节批次保留已完成成果；需部分失败验证 |
| FR-160 | 支持输出执行结果汇总及待处理事项 | Agent 流程已定义，待实际运行 | SKILL.md Execution 6 汇总与待处理；需真实输出 |
| FR-161 | 支持 Codex | Agent 流程已定义，待实际运行 | 标准 Skill + README Codex；需实际安装调用 |
| FR-162 | 支持 Antigravity（反重力） | Agent 流程已定义，待实际运行 | README Antigravity；需实际安装调用 |
| FR-163 | 支持 Grok Build | Agent 流程已定义，待实际运行 | README Grok Build；需实际安装调用 |
| FR-164 | 支持 Windows、Linux、macOS | 部分覆盖，尚有缺项 | 已确认历史CI 49134095180 三平台及PDF 15/15通过；第一轮修复CI 49138532931 11/15通过、4项排队；新增联合及生命周期CI仍待执行；实际客户端和当前版本尚待验 |
| FR-165 | 支持项目级安装与卸载 | Agent 流程已定义，待实际运行 | README -p 安装/卸载；需实际安装器测试 |
| FR-166 | 支持全局安装与卸载 | Agent 流程已定义，待实际运行 | README -g 安装/卸载；需实际安装器测试 |
| FR-167 | 支持 Skill 独立安装及版本升级 | Agent 流程已定义，待实际运行 | README 单独安装及 update；需实际安装器测试 |
| FR-168 | 支持通过 GitHub 仓库分发 | 代码/配置已编写，待最终验收 | GitHub 开发分支已提交；正式发布未合并 |
| FR-169 | 支持通过 find-skills 发现 | Agent 流程已定义，待实际运行 | 标准 SKILL.md 可发现结构；find-skills 实际检索待验 |
| FR-170 | 支持通过兼容的 Skill 安装工具安装 | Agent 流程已定义，待实际运行 | README Vercel Skills CLI；实际兼容验证待验 |

## 汇总

- 代码/配置已编写：93
- Agent 流程已定义：76
- 部分覆盖或缺项：1
- 最终验收通过：0 / 170（未进行全部真实客户端、真实系统及交付物端到端验收）

历史 CI：首次运行 49006353859 的 Linux/Python 3.10 和 3.12 各 8 个单元测试通过；Windows 两组因测试临时目录短路径未规范化而失败，已修正测试路径，重新验证以最新 Actions 为准。新增 Chromium、资产变更、压缩包测试及导入/标注能力以实际执行记录为准。

第二轮 CI：Actions [49006546255](https://github.com/xxuchen/dylanc-coding-skills/actions/runs/49006546255)，提交 `8911cca2d494afd9a168b8a6809cc1c1b7d91533`，6 个跨平台 Python helper 测试任务及 Linux/Windows 真实 Chromium fixture 测试任务均成功（8/8）。此证据仅适用于该提交，之后新增的资产哈希、打包、导入和标注等变更仍需最新提交的 CI 及相应专项验证。真实业务项目和三个 Agent 客户端尚未完成验收。

本轮补齐记录：提交 f913cb858e759e6eef3493066aeb4b075db80ae2 至 5ef09c3fb2558f58bf06feda2d49330f104d65a5：工具探测、质量报告、无变化更新保护、多格式配置、资产隔离、历史查询、账号配置和截图掩码。新增单元与 Chromium fixture 测试，结果以相应提交的 Actions 为准；尚未获得真实业务系统及三个 Agent 客户端验收证据，最终验收仍为 0/170。需求原文保持不变。

本轮开发：提交 23c8003bfb5c2a7ebb0984519faa48b1ab92a739 至 f87297a6c87e0083be146f496814ec3ab605b1d3，增加目录和跨章节引用、配置化质量检查与交付门禁、修订记录、单页静态站点、审核导入入库；新增测试及实际 Pandoc 文档 CI job。上一轮 Chromium/跨平台 CI 49007359806 已确认 8/8 全通过。本轮新增代码等待对应 CI，最终验收仍为 0/170。需求原文保持不变。

兼容性 P0 开发：适配上游 speckit-ext-test v0.4.0（main 提交 0255d972cc67b1fd2f6548032990167190265fc8）。禁止 Hook 隐式调用测试，新增 test-bind/test-check、测试证据及章节绑定门禁、v2 环境发现、截图候选索引。联合 CI 使用固定上游真实 Chromium/HTTP/SQLite fixture；测试结果需以实际 Actions 为准。当前适配器仅支持默认专用手册目录；真实业务系统与 Agent 客户端最终验收仍未完成。原170项需求未改变，最终验收仍为0/170。

本轮：提交 b8c8638cc8b6911bfd30f3736d14549cbbaf56b1 至 85dc89654d4539b9716756a092a90e8ae1cb5cff，增加人工内容保护、章节迁移、Git 历史比较恢复、章节批量检查点及生成/交付范围门禁。上轮 CI 49130501260 实际发现 Ubuntu 26.04 与上游固定 Playwright 不兼容、Pandoc 标题紧邻段落造成 HTML 锚点丢失；均已提交修正，仍须新 CI 确认。完整资产恢复、浏览器及导出续作、全流程日志仍保留部分覆盖；170 项原文及最终验收状态不变。

本轮按已确认8个任务包开发，提交 c1f3a2b97c207632ba25db5e324eccaeb6761b13 至 d678f3b1b3d91167c4096cb73983d9a6e14bf49a：审核导入和历史图片恢复、模板、脱敏和链接检查、操作证据、资产审计、多语言配置、导出续作、日志和跨平台CI。上一轮49131021627实际11/11 PASS；本轮新增测试以对应CI结果为准。非Web严格证据、非图像历史资产、Word/PDF渲染细节及全链路恢复仍有缺项。170项需求原文不变，最终验收仍0/170。

本轮针对剩余9项增强：0f1db3457760340ff9b80f62f4518233a7afb2ef 至 697319c2554780776a1cd0e49bdcf4ff0917cf29，新增Word/PDF链接检查、非Web上游原生JUnit映射、历史附件恢复、图片布局和分页配置、七阶段检查点及关联日志、PDF真实转换测试。已确认旧安全质量批次49132464509为11/11 PASS；最新扩展CI尚待执行。剩余4项仍为部分覆盖，所有真实客户端和客户业务验收仍未完成，170项原文及最终验收0/170不变。

本轮补齐最后四项中的三项实现路径：独立非Web原生执行、文档链接/图片核验与最终交付审核、Word文字水印。新增真实一次性子进程JUnit fixture、输出篡改检查及Word水印结构测试。FR-164仍部分覆盖；全部最新CI、实际客户模板渲染及三个Agent客户端尚未完成。170项原始需求及最终验收0/170保持不变；下一阶段冻结新增功能，进行170项逐项源码审查、缺陷修复及真实验收。

功能冻结后第一轮审查：[source-audit-round1.md](source-audit-round1.md)。已核对170项原文及编号一致性，逐项追溯实现路径，并提交 AUD-01～AUD-06 六组缺陷修复及回归用例。审查起点 48af29fbd33847c12f2e16922245daf7a4ba3113，追溯报告提交 0842b7fd6df5e017340c373388b29943331d4de7，对应回归 CI 49138532931 尚排队。静态追溯不等同于所有需求行为深审；C/A/P 和最终验收 0/170 保持不变。继续冻结新增功能，完成实际回归及真实验收后方可发布。

第二轮行为审查：[source-audit-round2.md](source-audit-round2.md)，修复 AUD-07～AUD-11，新增 [acceptance-protocol.md](acceptance-protocol.md)。FR-124 因当前缺少测试完成自动回调而调整为部分覆盖，原需求原文不变。最新修复回归未得结论，真实环境/客户端待验，最终验收仍0/170。禁止将覆盖率解释为验收通过率。

FR-124 兼容实现：新增 post_test.py 及 [post-test-handoff.md](post-test-handoff.md)，测试端独立开发 PR #2 基于 v0.4.0（0.4.1-dev），原证据格式不变，主分支未变更。仅显式测试 PASS 后 opt-in Agent 继续；新增测试及真实上游 fixture 衔接回归，实际客户端自动执行待验。最终验收仍0/170。

实际运行验收第一轮：[acceptance-run-round1.md](acceptance-run-round1.md)，新增真实业务生命周期fixture、上游测试到审核交付的机械端到端fixture、[实际客户端验收指引](client-acceptance.md)。历史CI15/15通过，最新代码回归仍排队；实际项目、客户模板、三个客户端不可访问。FR-124/164及C/A/P统计不变，最终验收0/170。
