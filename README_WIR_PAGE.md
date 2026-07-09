# WIR 页面使用说明

## 快速开始

A股 WIR V1 页面已生成完成。数据已内嵌到页面中，有三种打开方式：

### 方式一：直接打开（推荐）
双击打开项目根目录中的 `wir/web/index.html` 文件，页面会自动加载所有数据。

✓ 无需启动服务器  
✓ 支持离线访问  
✓ 最简单快速

### 方式二：本地服务器（Python）

```bash
# 方法 A：使用简单脚本启动
python3 wir/web/serve.py

# 方法 B：使用 HTTP 模块启动
cd wir/web && python3 -m http.server 8742 --bind 127.0.0.1

# 方法 C：使用 bash 脚本启动
bash wir/web/start_server.sh
```

然后访问：http://127.0.0.1:8742

✓ 支持 CORS（如需扩展）  
✓ 可指定自定义端口

### 方式三：重新生成页面数据

当底层数据更新时，重新运行以下命令生成最新页面数据：

```bash
# 仅重建页面数据（不重新采集）
python3 -m wir.scripts.pipeline.run --module A_SHARE --build-web-data

# 完整管道（采集→校验→聚合→页面）
python3 -m wir.scripts.pipeline.run --module A_SHARE --all

# 完整管道 + 归档
python3 -m wir.scripts.pipeline.run --module A_SHARE --all --archive --allow-partial-archive
```

## 页面内容

- **顶部**：模块周次、周期、完整度（COMPLETE/PARTIAL/FAILED）、置信度（HIGH/MEDIUM/LOW）
- **指数事实**：沪深300 / 中证A500 本周涨跌幅、最新交易日
- **成交额**：本周/上周日均成交额、周环比、20日均值对比
- **估值**：
  - 沪深300：PE TTM 14.45 (-0.55%)、PB 1.42（历史积累中）
  - 中证A500：PE TTM 16.67 (-0.89%)、PB 暂未接入
- **数据质量**：各指标的新鲜度、校验状态、来源权威性
- **历史周次**：切换查看不同周次的归档快照

## 数据刷新

页面中的所有数据均来自本地生成的 `wir/web/data/wir_data.json` 文件。

修改底层数据后，执行上述任一命令重新生成即可。页面无需手动刷新。

## 故障排查

### 问题：页面显示"数据未加载"

**原因**：尚未运行生成数据的命令

**解决**：
```bash
python3 -m wir.scripts.pipeline.run --module A_SHARE --build-web-data
```

### 问题：历史周次为空

**原因**：尚未执行过归档命令

**解决**：
```bash
python3 -m wir.scripts.pipeline.run --module A_SHARE --all --archive --allow-partial-archive
```

### 问题：估值显示"暂未接入"或"数据缺失"

**原因**：中证A500 PB 官方无数据、或沪深300 PB 首次采集待积累

**预期**：正常。等待数据积累或官方数据源更新。

## 技术细节

### 架构

```
采集器          事实层           模块聚合          归档              页面
↓               ↓                ↓                ↓                ↓
index_collector → fact files → module_builder → archives → web adapter → HTML/JS
turnover       (single indicator)              (versions)  (ViewModel)   (static)
valuation
```

### 数据流

1. 各采集器写入单指标事实：`wir/data/facts/{type}/{indicator}.json`
2. 统一模块构建器读取并聚合：`wir/data/facts/modules/a_share_weekly.json`
3. 归档系统生成不可变快照：`wir/data/archive/modules/A_SHARE/{week_id}-v{n}.json`
4. 页面适配层转换为视图模型：`wir/web/data_adapter/builder.py`
5. 嵌入到 JS 全局变量：`wir/web/data/wir_data.js`
6. 页面脚本渲染：`wir/web/assets/app.js`

### 配置

- 必需指标（5个）：`wir/config/module_requirements.json`
- 指标类型定义：`wir/scripts/module_facts/config.py`
- 页面生成代码：`wir/web/data_adapter/builder.py`

## 联系

问题或建议请参考本项目实施报告：
`wir/data/validation/a_share_wir_v1_implementation_report.md`
