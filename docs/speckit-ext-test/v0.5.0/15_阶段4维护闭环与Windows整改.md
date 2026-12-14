# 阶段4维护闭环候选及Windows整改

基础提交 8dc2ae62f34e9e02dfe1baa0d8119bd8a9155d0f 的CI [49308319391](https://github.com/xxuchen/dylanc-coding-skills/actions/runs/49308319391) 已完成：Linux两组自测及Windows/Linux原真实浏览器/API/DB回归通过；Windows Python3.10/3.12各有4项runtime自测因空闲端口TCP connect timeout失败，原安全策略阻塞。此次改用Windows GetExtendedTcpTable IPv4/IPv6 listener检查，未知状态仍阻塞。修复提交 df28b13f0afa861cfef0274ade33c200fec9f7c7，实际新CI待验证。

维护实现：maintain.py inventory/record/history，显式maintain/all/scoped入口；verify.py绑定全部维护check及当前native/runtime/artifact；原gate重算；本轮VERIFIED_IN_RUN/VALID_IN_RUN及历史STALE，product defect要求原FAIL和native case映射。knowledge.py可选known_defects，reconcile保留历史缺陷来源和scope，scope_contract要求受影响defect:<id>关联回归。新增test_maintain.py，实际HTTP/SQLite fixture、合成评审；新增run_maintenance_fixture.py在真实CI任务中运行pytest正负例，实际业务金额错误必须得到FAIL及PRODUCT_FAILURE。维护和程序自测不等同真实独立Agent验收。

状态PARTIAL，未完成全量动态发现、真实独立审核、通用Java/Vue适配、真实数据归属及清理、完整迁移、实际Token及漏检率目标、全部FR验收；main不变。已归档原116项追踪（无完整FR PASS）。
