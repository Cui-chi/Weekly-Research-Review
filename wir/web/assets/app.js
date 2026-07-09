/* WIR 独立页面渲染逻辑。
 * 只读取本地生成的 window.WIR_DATA（data/wir_data.js），不发起任何远程行情请求。
 * 缺失值一律显示占位文案，绝不显示为 0。
 * 支持 A股 / 美股 模块本地切换：切换不触发任何网络请求。 */
(function () {
  "use strict";

  var app = document.getElementById("app");

  // ---------- 工具 ----------
  function esc(text) {
    return String(text == null ? "" : text).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }
  function isNum(v) { return typeof v === "number" && isFinite(v); }
  function fmtPct(v, digits) {
    if (!isNum(v)) return null;
    var d = digits == null ? 2 : digits;
    var s = (v * 100).toFixed(d);
    return (v > 0 ? "+" : "") + s + "%";
  }
  function fmtNum(v, digits) {
    if (!isNum(v)) return null;
    return v.toFixed(digits == null ? 2 : digits);
  }
  function fmtSigned(v, digits) {
    if (!isNum(v)) return null;
    var s = v.toFixed(digits == null ? 2 : digits);
    return (v > 0 ? "+" : "") + s;
  }
  function fmtYi(v) { // 元 -> 亿元
    if (!isNum(v)) return null;
    return (v / 1e8).toLocaleString("zh-CN", { maximumFractionDigits: 0 }) + " 亿元";
  }
  function orMissing(text, placeholder) {
    return text == null ? '<span class="badge info">' + esc(placeholder || "数据缺失") + "</span>" : esc(text);
  }
  function shortTime(value) {
    return value ? String(value).slice(0, 19).replace("T", " ") : null;
  }

  // ---------- 状态标签 ----------
  var DATA_STATUS = {
    FRESH: ["ok", "数据新鲜"], STALE: ["bad", "数据过期"], UNKNOWN: ["warn", "新鲜度未知"]
  };
  var VALIDATION = {
    PASS: ["ok", "双源校验通过"],
    PASS_WITH_STALE_BACKUP: ["warn", "备源滞后"],
    PRIMARY_ONLY: ["warn", "仅主源"],
    FAIL: ["bad", "校验失败"],
    UNAVAILABLE: ["bad", "校验不可用"]
  };
  var AUTHORITY = {
    OFFICIAL_GOVERNMENT: "官方·政府",
    OFFICIAL_EXCHANGE: "官方·交易所",
    OFFICIAL_INDEX_PROVIDER: "官方·指数公司",
    VERIFIED_MARKET_SOURCE: "已核验市场源",
    NON_OFFICIAL_MARKET_SOURCE: "非官方市场源",
    UNKNOWN: "来源未知"
  };
  var COMPLETENESS = {
    COMPLETE: ["ok", "完整 COMPLETE"], PARTIAL: ["warn", "部分 PARTIAL"], FAILED: ["bad", "失败 FAILED"]
  };
  var CONFIDENCE = {
    HIGH: ["ok", "置信度 HIGH"], MEDIUM: ["warn", "置信度 MEDIUM"],
    LOW: ["bad", "置信度 LOW"], UNKNOWN: ["bad", "置信度 UNKNOWN"]
  };
  var PB_STATUS = {
    NOT_AVAILABLE: "暂未接入", MISSING: "数据缺失", NO_HISTORY: "历史积累中"
  };
  var JOB_STATUS = {
    RUNNING: ["info", "运行中"],
    SUCCESS: ["ok", "成功"],
    PARTIAL_SUCCESS: ["warn", "部分成功"],
    FAILED: ["bad", "失败"],
    SKIPPED: ["info", "已跳过"]
  };

  function badge(map, key, fallback) {
    var conf = map[key];
    if (!conf) return '<span class="badge info">' + esc(fallback || key || "未知") + "</span>";
    return '<span class="badge ' + conf[0] + '">' + esc(conf[1]) + "</span>";
  }

  // ---------- 模块切换 ----------
  function renderModuleTabs(state) {
    var modules = state.availableModules;
    if (!modules || modules.length < 2) return "";
    var buttons = modules.map(function (m) {
      var label = state.moduleLabels[m] || m;
      return '<button data-module="' + esc(m) + '" class="' + (state.module === m ? "active" : "") + '">' +
        esc(label) + "</button>";
    }).join("");
    return '<div class="card"><div class="history-bar module-tabs">' + buttons + "</div>" +
      '<div class="history-note">模块切换仅读取本地已生成数据，不发起远程请求。</div></div>';
  }

  // ---------- 区块渲染 ----------
  function renderHead(vm, ctx) {
    var m = vm.module || {};
    var badges = badge(COMPLETENESS, m.completeness_status) + " " + badge(CONFIDENCE, m.confidence_level) +
      (m.partial_week ? ' <span class="badge warn">部分周</span>' : ' <span class="badge ok">整周</span>');
    var viewNote = ctx.isHistory
      ? '<span class="badge info">历史归档 · v' + esc(ctx.version) + "</span>"
      : '<span class="badge info">当前周</span>';
    return (
      '<div class="card">' +
      '<div class="page-head"><h1>WIR 周度投资事实</h1>' +
      '<span class="subtitle">Weekly Investment Review · 仅展示事实，不构成投资建议</span></div>' +
      '<div>' + viewNote + " " + badges + "</div>" +
      '<div class="meta-grid">' +
      metaItem("当前模块", ctx.moduleLabel || "A股") +
      metaItem("周次", m.week_id) +
      metaItem("周期", (m.period_start || "—") + " ~ " + (m.period_end || "—")) +
      metaItem("数据截止", m.data_cutoff) +
      metaItem("构建时间", shortTime(m.generated_at)) +
      (ctx.isHistory ? metaItem("归档时间", shortTime(ctx.archivedAt)) : "") +
      "</div></div>"
    );
  }
  function metaItem(k, v) {
    return '<div class="meta-item"><div class="k">' + esc(k) + '</div><div class="v">' + orMissing(v) + "</div></div>";
  }

  function factStatusLine(f) {
    return badge(DATA_STATUS, f.data_status) + " " + badge(VALIDATION, f.validation_status) +
      ' <span class="badge info">' + esc(AUTHORITY[f.source_authority] || "来源未知") + "</span>" +
      (f.week_id_conflict ? ' <span class="badge bad">周次冲突</span>' : "");
  }

  function renderIndices(indices) {
    if (!indices || !indices.length) {
      return card("指数事实", "本周指数涨跌幅", '<div class="banner warn">指数事实缺失。</div>');
    }
    var tiles = indices.map(function (f) {
      var value = fmtPct(f.weekly_return);
      return (
        '<div class="fact-tile">' +
        '<div class="name"><span>' + esc(f.name || f.indicator) + " 本周涨跌</span></div>" +
        (value != null
          ? '<div class="value num">' + esc(value) + "</div>"
          : '<div class="missing">数据缺失</div>') +
        '<div class="sub">最新交易日：' + orMissing(f.latest_trade_date) + "</div>" +
        '<div class="sub" style="margin-top:6px">' + factStatusLine(f) + "</div>" +
        "</div>"
      );
    }).join("");
    return card("指数事实", "本周涨跌幅按本地标准化数据计算", '<div class="fact-grid">' + tiles + "</div>");
  }

  function renderTurnover(t) {
    if (!t) {
      return card("成交额", "沪深两市股票成交额", '<div class="banner warn">成交额事实暂未接入或缺失。</div>');
    }
    var rows = [
      ["本周日均成交额", fmtYi(t.current_week_avg_amount_cny)],
      ["上周日均成交额", fmtYi(t.previous_week_avg_amount_cny)],
      ["周环比（日均）", fmtPct(t.wow_change)],
      ["最近20日均值", fmtYi(t.rolling_20d_avg_amount_cny)],
      ["相对20日均值", fmtPct(t.vs_20d_avg)],
      ["本周有效交易日", isNum(t.current_week_trade_days) ? String(t.current_week_trade_days) : null],
      ["最新交易日", t.latest_trade_date]
    ].map(function (pair) {
      return "<tr><th>" + esc(pair[0]) + '</th><td class="num">' + orMissing(pair[1]) + "</td></tr>";
    }).join("");
    return card("成交额（" + esc(t.name || "沪深两市股票成交额") + "）",
      factStatusLine(t),
      '<table class="kv-table">' + rows + "</table>", true);
  }

  function renderYields(yields) {
    if (!yields || !yields.length) {
      return card("利率", "美国国债收益率与TIPS实际利率", '<div class="banner warn">利率事实缺失。</div>');
    }
    var tiles = yields.map(function (y) {
      var value = fmtNum(y.latest_value_percent);
      var bp = fmtSigned(y.weekly_change_basis_points, 1);
      return (
        '<div class="fact-tile">' +
        '<div class="name"><span>' + esc(y.name || y.indicator) + "</span></div>" +
        (value != null
          ? '<div class="value num">' + esc(value) + "%</div>"
          : '<div class="missing">数据缺失</div>') +
        '<div class="sub num">周变化：' + (bp != null ? esc(bp) + " bp（" +
          esc(fmtSigned(y.weekly_change_percentage_points, 4) || "—") + " 个百分点）" :
          orMissing(null, "缺少上周数据")) + "</div>" +
        '<div class="sub">最新观察日期：' + orMissing(y.latest_observation_date) + "</div>" +
        '<div class="sub" style="margin-top:6px">' + factStatusLine(y) + "</div>" +
        "</div>"
      );
    }).join("");
    return card("利率", "周变化主口径为基点/百分点；TIPS实际利率可为负",
      '<div class="fact-grid">' + tiles + "</div>");
  }

  function renderMarketIndicators(items) {
    if (!items || !items.length) {
      return card("美元与波动率", "美元指数与VIX", '<div class="banner warn">指标事实缺失。</div>');
    }
    var tiles = items.map(function (f) {
      var value = fmtNum(f.latest_value);
      var change = fmtSigned(f.weekly_change, 2);
      var rel = fmtPct(f.weekly_return);
      return (
        '<div class="fact-tile">' +
        '<div class="name"><span>' + esc(f.name || f.indicator) + "</span></div>" +
        (value != null
          ? '<div class="value num">' + esc(value) + "</div>"
          : '<div class="missing">数据缺失</div>') +
        '<div class="sub num">周变化：' + (change != null ? esc(change) +
          (rel != null ? "（" + esc(rel) + "）" : "") : orMissing(null, "缺少上周数据")) + "</div>" +
        '<div class="sub">最新观察日期：' + orMissing(f.latest_observation_date) + "</div>" +
        (f.caliber_note ? '<div class="sub">口径：' + esc(f.caliber_note) + "</div>" : "") +
        '<div class="sub" style="margin-top:6px">' + factStatusLine(f) + "</div>" +
        "</div>"
      );
    }).join("");
    return card("美元与波动率", "美元指数为美联储H.10广义名义美元指数（非DXY）",
      '<div class="fact-grid">' + tiles + "</div>");
  }

  function renderValuations(valuations, moduleId) {
    var note = moduleId === "US_EQUITY"
      ? "指数估值（PE TTM / PB）"
      : "PE为滚动市盈率（TTM），来源：中证指数有限公司";
    if (!valuations || !valuations.length) {
      return card("估值", note, '<div class="banner warn">估值暂未接入。</div>');
    }
    var tiles = valuations.map(function (v) {
      var peText = fmtNum(v.pe_ttm);
      var peChange = fmtPct(v.pe_weekly_change);
      var pbText = fmtNum(v.pb);
      var pbChange = fmtPct(v.pb_weekly_change);
      var pbNote = v.pb == null
        ? '<span class="badge info">' + esc(PB_STATUS[v.pb_status] || "数据缺失") + "</span>"
        : esc(pbText) + (pbChange != null ? '（周变化 ' + esc(pbChange) + "）"
          : '（' + esc(PB_STATUS[v.pb_status] || "上周数据缺失") + "）");
      return (
        '<div class="fact-tile">' +
        '<div class="name"><span>' + esc(v.name || v.indicator) + "</span></div>" +
        (peText != null
          ? '<div class="value num">PE TTM ' + esc(peText) + "</div>"
          : '<div class="missing">PE 数据缺失</div>') +
        '<div class="sub num">上周变化：' + orMissing(peChange, "缺少上周数据") + "</div>" +
        '<div class="sub num">PB：' + pbNote + "</div>" +
        '<div class="sub">最新估值日期：' + orMissing(v.latest_observation_date) + "</div>" +
        '<div class="sub" style="margin-top:6px">' + factStatusLine(v) + "</div>" +
        "</div>"
      );
    }).join("");
    return card("估值", note, '<div class="fact-grid">' + tiles + "</div>");
  }

  function renderQuality(q) {
    if (!q) return "";
    var comp = q.completeness || {};
    var conf = q.confidence || {};
    var lists = "";
    if ((comp.missing_indicators || []).length) {
      lists += '<div class="banner warn">缺失指标：' + esc(comp.missing_indicators.join("、")) + "</div>";
    }
    if ((comp.failed_indicators || []).length) {
      lists += '<div class="banner bad">失败指标：' + esc(comp.failed_indicators.join("、")) + "</div>";
    }
    var reasons = (conf.reasons || []).map(function (r) { return "<li>" + esc(r) + "</li>"; }).join("");
    var rows = (q.indicators || []).map(function (f) {
      return "<tr><td>" + esc(f.name || f.indicator) + "</td><td>" + esc(f.indicator) + "</td><td>" +
        badge(DATA_STATUS, f.data_status) + "</td><td>" + badge(VALIDATION, f.validation_status) +
        "</td><td>" + esc(AUTHORITY[f.source_authority] || "未知") + "</td></tr>";
    }).join("");
    var body =
      "<div>" + badge(COMPLETENESS, comp.status) + " " + badge(CONFIDENCE, conf.level) +
      ' <span class="badge info">必需 ' + esc(comp.available_count == null ? "—" : comp.available_count) +
      "/" + esc(comp.required_count == null ? "—" : comp.required_count) + "</span></div>" +
      lists +
      (reasons ? '<div class="card-note" style="margin-top:10px">置信度原因：</div><ul class="reasons">' + reasons + "</ul>" : "") +
      '<details class="sources"><summary>各指标状态与来源明细</summary>' +
      '<table class="kv-table"><tr><th>指标</th><th>代码</th><th>数据状态</th><th>校验状态</th><th>来源权威</th></tr>' +
      rows + "</table></details>";
    return card("数据质量", "完整度与置信度为两个独立维度", body, true);
  }

  function renderNetworkStatus(auto, moduleId) {
    var recent = auto.recent_executions || [];
    var latestExec = recent.length ? recent[0] : null;
    if (!latestExec || !latestExec.ok) return "";
    var net = latestExec.network_check || {};
    var retry = latestExec.retry_info || {};

    var netBadge = net.network_available === true ? '<span class="badge ok">网络可用</span>'
      : net.network_available === false ? '<span class="badge bad">网络不可用</span>'
      : '<span class="badge info">未检测</span>';
    var dnsBadge = net.dns_available == null ? orMissing(null)
      : (net.dns_available ? '<span class="badge ok">正常</span>' : '<span class="badge bad">失败</span>');
    var netMeta =
      '<div class="meta-grid">' +
      metaItem("最近网络检查时间", shortTime(net.checked_at)) +
      '<div class="meta-item"><div class="k">通用网络状态</div><div class="v">' + netBadge + "</div></div>" +
      '<div class="meta-item"><div class="k">DNS状态</div><div class="v">' + dnsBadge + "</div></div>" +
      metaItem("相关数据源可达", net.module_targets_total
        ? (net.module_targets_reachable + "/" + net.module_targets_total) : null) +
      "</div>";

    var mainBanner = "";
    var retryBlock = "";
    if (latestExec.status === "SKIPPED" && retry.waiting_for_network) {
      mainBanner = '<div class="banner warn">本次未刷新：' + esc(latestExec.friendly_message || "当前网络不可用") + "</div>";
      if (retry.waiting_for_catch_up) {
        retryBlock = '<div class="banner bad">重试已耗尽（' + esc(retry.retry_count) + "/" + esc(retry.max_retries) +
          "），等待下次联网后自动补偿（CATCH_UP）。</div>";
      } else {
        retryBlock = '<div class="banner warn">状态：等待联网　已重试：' + esc(retry.retry_count) + "/" + esc(retry.max_retries) +
          (retry.next_retry_at ? "　下次重试：" + esc(shortTime(retry.next_retry_at)) : "") + "</div>";
      }
    } else if (retry.retry_count > 0) {
      retryBlock = '<div class="banner info">本次共重试 ' + esc(retry.retry_count) + " 次（原因：" +
        esc(errorCodeLabel(retry.retry_reason)) + "）后" +
        (latestExec.status === "SUCCESS" || latestExec.status === "PARTIAL_SUCCESS" ? "恢复成功。" : "仍未成功。") + "</div>";
    }

    var successCatchUp = (auto.latest_success || {}).catch_up_info || {};
    var catchUpBlock = "";
    if ((successCatchUp.catch_up_for_execution_ids || []).length) {
      catchUpBlock = '<div class="banner ok">此前 ' + esc(successCatchUp.catch_up_for_execution_ids.length) +
        " 次任务因无网跳过，已于 " + esc(shortTime(successCatchUp.catch_up_completed_at) || "—") +
        " 自动补偿成功。</div>";
    }

    return card("网络与补偿状态", "任务触发时的联网检测、重试与自动补偿情况（仅当前模块，不代表通用网络长期状态）",
      mainBanner + netMeta + retryBlock + catchUpBlock, true);
  }

  function errorCodeLabel(code) {
    var labels = {
      NETWORK_UNAVAILABLE: "当前无可用网络", DNS_RESOLUTION_FAILED: "DNS解析失败",
      GENERAL_HTTPS_UNAVAILABLE: "通用网络不可用", SOURCE_UNREACHABLE: "数据源不可达",
      SOURCE_TIMEOUT: "数据源请求超时", SOURCE_HTTP_ERROR: "数据源返回错误状态码",
      SOURCE_EMPTY_RESPONSE: "数据源返回空数据", SOURCE_PARSE_ERROR: "数据解析失败",
      SOURCE_VALIDATION_FAILED: "数据校验未通过"
    };
    return labels[code] || code || "未知原因";
  }

  function renderAutomation(auto, moduleId) {
    auto = auto || {};
    var latest = auto.latest || {};
    var latestSuccess = auto.latest_success || {};
    var recent = auto.recent_executions || [];
    var summary = auto.weekly_summary || {};
    if (!latest.latest_execution_id && !recent.length) {
      return card("自动化运行状态", "本地 launchd 与手动任务执行记录（当前模块）",
        '<div class="banner warn">暂无任务执行记录。</div>');
    }
    var failBanner = "";
    if ((latest.latest_status === "FAILED" || latest.latest_status === "SKIPPED") && latest.latest_successful_execution_id
        && latest.latest_successful_execution_id !== latest.latest_execution_id) {
      var successDate = ((latestSuccess.data_result || {}).latest_trade_date)
        || ((latestSuccess.data_result || {}).latest_us_trade_date);
      failBanner = '<div class="banner bad">最近刷新未成功，当前继续展示上一次成功数据' +
        (successDate ? "（" + esc(successDate) + "）" : "") + "。刷新时间：" +
        esc(shortTime(latest.latest_finished_at) || "—") +
        "；最近成功：" + esc(shortTime(latest.latest_successful_finished_at) || "—") + "</div>";
    }
    var networkCard = renderNetworkStatus(auto, moduleId);
    var data = latest.latest_data_result || {};
    var latestExecution = recent.length ? recent[0] : {};
    var dateItems = moduleId === "US_EQUITY"
      ? metaItem("最新美股交易日", data.latest_us_trade_date) +
        metaItem("最新利率观察日", data.latest_yield_date) +
        metaItem("最新美元指数日期", data.latest_dollar_index_date) +
        metaItem("最新VIX日期", data.latest_vix_date) +
        metaItem("最新估值日期", data.latest_valuation_date)
      : metaItem("最新交易日", data.latest_trade_date) +
        metaItem("最新成交额日期", data.latest_turnover_date) +
        metaItem("最新估值日期", data.latest_valuation_date);
    var meta =
      '<div class="meta-grid">' +
      metaItem("最近任务名称", latest.latest_job_name) +
      metaItem("触发类型", latest.latest_trigger_type) +
      metaItem("开始时间", shortTime(latest.latest_started_at)) +
      metaItem("结束时间", shortTime(latest.latest_finished_at)) +
      '<div class="meta-item"><div class="k">总状态</div><div class="v">' + badge(JOB_STATUS, latest.latest_status) + "</div></div>" +
      metaItem("耗时", latestExecution.duration_ms == null ? null : latestExecution.duration_ms + " ms") +
      metaItem("退出码", latestExecution.exit_code) +
      dateItems +
      metaItem("模块完整度", data.module_completeness) +
      metaItem("模块置信度", data.module_confidence) +
      metaItem("是否完成归档", data.archive_created ? "是" : "否") +
      "</div>";
    var steps = renderExecutionDetails(latestExecution);
    var history = renderExecutionHistory(recent, moduleId);
    var week =
      '<div class="card-note">本周任务统计：执行 ' + esc(summary.execution_count == null ? "—" : summary.execution_count) +
      " 次，成功 " + esc(summary.success_count == null ? "—" : summary.success_count) +
      "，部分成功 " + esc(summary.partial_success_count == null ? "—" : summary.partial_success_count) +
      "，失败 " + esc(summary.failed_count == null ? "—" : summary.failed_count) +
      "，跳过 " + esc(summary.skipped_count == null ? "—" : summary.skipped_count) + "。</div>";
    return networkCard + card("自动化运行状态", "本地任务执行记录与页面刷新状态（仅当前模块任务）",
      failBanner + meta + steps + history + week, true);
  }

  function renderExecutionDetails(execution) {
    if (!execution || !execution.steps) return "";
    var rows = execution.steps.map(function (s) {
      return "<tr><td>" + esc(s.step) + "</td><td>" + badge(JOB_STATUS, s.status, s.status) +
        "</td><td>" + esc(s.duration_ms == null ? "—" : s.duration_ms + " ms") +
        "</td><td>" + esc(s.retry_count == null ? 0 : s.retry_count) +
        "</td><td>" + esc(s.message || "—") +
        "</td><td>" + esc((s.errors || []).join(" | ") || s.error_code || "—") +
        "</td><td>" + esc(JSON.stringify(s.output_dates || {})) + "</td></tr>";
    }).join("");
    return '<details class="sources"><summary>步骤详情</summary><table class="kv-table">' +
      "<tr><th>步骤</th><th>状态</th><th>耗时</th><th>重试</th><th>摘要</th><th>错误</th><th>输出日期</th></tr>" +
      rows + "</table></details>";
  }

  function shortId(id) {
    if (!id) return "—";
    var parts = String(id).split("-");
    return parts.length > 2 ? parts.slice(-2).join("-") : id;
  }

  function renderExecutionHistory(recent, moduleId) {
    if (!recent || !recent.length) return "";
    var dateKey = moduleId === "US_EQUITY" ? "latest_us_trade_date" : "latest_trade_date";
    var rows = recent.slice(0, 20).map(function (e) {
      var data = e.data_result || {};
      var retry = e.retry_info || {};
      var catchUp = e.catch_up_info || {};
      var retryCell = (retry.retry_count || 0) + "/" + (retry.max_retries == null ? "—" : retry.max_retries);
      var waitingCell = retry.waiting_for_network ? '<span class="badge warn">等待联网</span>'
        : (retry.waiting_for_catch_up ? '<span class="badge bad">等待补偿</span>' : "—");
      var catchUpCell = (catchUp.catch_up_for_execution_ids || []).length
        ? '<span class="badge ok">补偿了' + catchUp.catch_up_for_execution_ids.length + "次</span>" : "—";
      return "<tr><td>" + esc(shortTime(e.started_at) || "—") +
        "</td><td>" + esc(e.job_name || "—") +
        "</td><td>" + esc(e.trigger_type || "—") +
        "</td><td title=\"" + esc(retry.root_execution_id || "") + "\">" + esc(shortId(retry.root_execution_id)) +
        "</td><td>" + badge(JOB_STATUS, e.status, e.status) +
        "</td><td>" + esc(e.duration_ms == null ? "—" : e.duration_ms + " ms") +
        "</td><td>" + esc(data[dateKey] || "—") +
        "</td><td>" + esc(data.archive_created ? "是" : "否") +
        "</td><td>" + retryCell +
        "</td><td>" + waitingCell +
        "</td><td>" + catchUpCell + "</td></tr>";
    }).join("");
    return '<details class="sources"><summary>历史任务列表（最近20次，含重试与补偿关联）</summary><table class="kv-table">' +
      "<tr><th>执行时间</th><th>任务名称</th><th>触发类型</th><th>根执行ID</th><th>状态</th><th>耗时</th>" +
      "<th>最新数据日期</th><th>是否归档</th><th>重试次数</th><th>联网/补偿等待</th><th>补偿结果</th></tr>" +
      rows + "</table></details>";
  }

  function card(title, note, body, noteIsHtml) {
    return '<div class="card"><h2>' + esc(title) + "</h2>" +
      (note ? '<p class="card-note">' + (noteIsHtml ? note : esc(note)) + "</p>" : "") +
      body + "</div>";
  }

  // ---------- 历史周次（按当前模块） ----------
  function renderHistoryBar(moduleData, state) {
    var buttons = ['<button data-week="__current__" class="' + (state.week === "__current__" ? "active" : "") + '">当前周</button>'];
    (moduleData.history || []).forEach(function (h) {
      var key = h.week_id + "-v" + h.version;
      var label = h.week_id + "（v" + h.version + (h.ok ? "" : " · 损坏") + "）";
      buttons.push('<button data-week="' + esc(key) + '" class="' + (state.week === key ? "active" : "") + '"' +
        (h.ok ? "" : ' data-broken="1"') + ">" + esc(label) + "</button>");
    });
    var note = (moduleData.history || []).length
      ? "点击周次可切换查看历史归档；归档为不可变快照（仅当前模块）。"
      : "暂无历史归档周次（完成整周后运行归档命令生成）。";
    return card("历史周次", null, '<div class="history-bar week-bar">' + buttons.join("") + "</div>" +
      '<div class="history-note">' + esc(note) + "</div>");
  }

  function renderSections(vm, moduleId, auto, isHistory) {
    var html = "";
    html += renderIndices(vm.indices);
    if (moduleId === "US_EQUITY") {
      html += renderYields(vm.yields);
      html += renderMarketIndicators(vm.market_indicators);
    } else {
      html += renderTurnover(vm.turnover);
    }
    html += renderValuations(vm.valuations, moduleId);
    html += renderQuality(vm.data_quality);
    if (!isHistory) {
      html += renderAutomation(auto, moduleId);
    }
    return html;
  }

  // ---------- 主渲染 ----------
  function renderView(data, state) {
    var html = renderModuleTabs(state);
    var moduleData = (data.modules || {})[state.module] || {};
    var moduleLabel = state.moduleLabels[state.module] || state.module;
    var current = moduleData.current || {};
    if (state.week === "__current__") {
      if (current.ok && current.viewmodel) {
        html += renderHead(current.viewmodel, { isHistory: false, moduleLabel: moduleLabel });
        html += renderSections(current.viewmodel, state.module, moduleData.automation, false);
      } else {
        html += '<div class="card"><h1>WIR 周度投资事实</h1></div>' +
          '<div class="banner bad">当前周数据不可用：' + esc(current.error || "未知错误") + "</div>" +
          renderAutomation(moduleData.automation, state.module);
      }
    } else {
      var entry = (moduleData.history || []).find(function (h) { return h.week_id + "-v" + h.version === state.week; });
      if (!entry) {
        html += '<div class="banner bad">未找到所选归档周次。</div>';
      } else if (!entry.ok || !entry.viewmodel) {
        html += '<div class="card"><h1>WIR 周度投资事实</h1></div>' +
          '<div class="banner bad">该归档不可用：' + esc(entry.error || "文件损坏") + "</div>";
      } else {
        html += renderHead(entry.viewmodel, { isHistory: true, version: entry.version, archivedAt: entry.archived_at, moduleLabel: moduleLabel });
        html += renderSections(entry.viewmodel, state.module, null, true);
      }
    }
    html += renderHistoryBar(moduleData, state);
    html += '<div class="footer-note">数据生成时间：' + esc(data.generated_at || "—") +
      " · 页面只读取本地事实与归档文件，不请求远程行情接口。</div>";
    app.innerHTML = html;
    app.querySelectorAll(".week-bar button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.week = btn.getAttribute("data-week");
        renderView(data, state);
      });
    });
    app.querySelectorAll(".module-tabs button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.module = btn.getAttribute("data-module");
        state.week = "__current__"; // A股与美股历史归档相互独立
        renderView(data, state);
      });
    });
  }

  function normalizeData(raw) {
    if (raw && raw.modules) return raw;
    // 兼容旧版单模块数据文件
    var moduleId = (raw && raw.module_id) || "A_SHARE";
    var wrapped = { generated_at: raw ? raw.generated_at : null, available_modules: [moduleId], module_labels: {}, default_module: moduleId, modules: {} };
    wrapped.modules[moduleId] = raw || {};
    return wrapped;
  }

  try {
    if (!window.WIR_DATA) return; // 保留HTML中的引导错误提示
    var data = normalizeData(window.WIR_DATA);
    var state = {
      module: data.default_module || "A_SHARE",
      week: "__current__",
      availableModules: data.available_modules || ["A_SHARE"],
      moduleLabels: data.module_labels || { A_SHARE: "A股", US_EQUITY: "美股" }
    };
    renderView(data, state);
  } catch (err) {
    app.innerHTML = '<div class="banner bad">页面渲染失败：' + esc(err && err.message) + "</div>";
  }
})();
