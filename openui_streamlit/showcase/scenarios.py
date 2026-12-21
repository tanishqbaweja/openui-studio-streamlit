"""Curated zero-key OpenUI Lang 1.0 scenarios for live streaming in Streamlit."""

SCENARIO_REVENUE_OPS = """$filter = ""
$sortBy = "mrr"
root = Stack([header, kpis, controls, charts, tableCard])
header = Card([CardHeader("Revenue & Operations Pulse", "Streamed progressively with OpenUI Lang 1.0 + Plotly + Streamlit")], "sunk")
kpis = OverviewCardBlock([kpi1, kpi2, kpi3])
kpi1 = OverviewCardItem("k1", IconText(Icon("dollar-sign"), "inverted", "md", "Monthly Recurring Revenue", "Updated live"), MetricIndicatorInline("$148,200", "vs last month", {direction: "up", value: 14.2}))
kpi2 = OverviewCardItem("k2", IconText(Icon("users"), "info", "md", "Active Enterprise Seats", "Across 42 accounts"), MetricIndicatorInline("2,840", "net additions", {direction: "up", value: 8.6}))
kpi3 = OverviewCardItem("k3", IconText(Icon("alert-triangle"), "warning", "md", "Open Escalations", "P1 + P2 queue"), MetricIndicatorInline("3", "SLA compliance 99.4%", {direction: "down", value: 25.0}))
controls = Card([Stack([searchCtrl, sortCtrl], "row")], "card")
searchCtrl = FormControl("Filter accounts", Input("filter", "Type Acme, Horizon, Vertex...", "text", null, $filter))
sortCtrl = FormControl("Sort metric", Select("sortBy", [SelectItem("mrr", "MRR ($)"), SelectItem("seats", "Seats"), SelectItem("health", "Health Score")], null, null, $sortBy))
charts = Card([CardHeader("Growth & Mix", "Switch chart views natively"), Tabs([TabItem("rev", "Revenue Trend", [areaChart]), TabItem("mix", "Plan Mix", [pieChart]), TabItem("cap", "Regional Radar", [radarChart])])])
areaChart = AreaChart(["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], [Series("Enterprise", [88000, 96000, 108000, 119000, 134000, 148200]), Series("Self-Serve", [32000, 35000, 39000, 42000, 46000, 51000])], "natural", "Month", "USD")
pieChart = PieChart(["Enterprise", "Growth", "Starter"], [148200, 51000, 18500], "donut")
radarChart = RadarChart(["NA", "EMEA", "APAC", "LATAM", "ANZ"], [Series("Target", [90, 85, 80, 70, 75]), Series("Actual", [96, 88, 84, 72, 81])])
accounts = Query("get_accounts", {search: $filter, sortBy: $sortBy}, {rows: [{name: "Acme Cloud", tier: "Enterprise", mrr: 42000, seats: 620, health: 96, status: "healthy"}, {name: "Horizon Bio", tier: "Enterprise", mrr: 36500, seats: 480, health: 78, status: "watch"}, {name: "Vertex Robotics", tier: "Growth", mrr: 18400, seats: 210, health: 92, status: "healthy"}]})
sortedAccounts = @Sort(accounts.rows, $sortBy, "desc")
filteredAccounts = $filter == "" ? sortedAccounts : @Filter(sortedAccounts, "name", "contains", $filter)
tableCard = Card([CardHeader("Account Portfolio", "Filtered & sorted client-side with @Filter and @Sort"), Table([Col("Account", filteredAccounts.name), Col("Tier", filteredAccounts.tier), Col("MRR ($)", filteredAccounts.mrr, "number"), Col("Seats", filteredAccounts.seats, "number"), Col("Status", @Each(filteredAccounts, "a", Tag(a.status, null, "sm", a.status == "healthy" ? "success" : "warning")))])])
"""

SCENARIO_CONFIGURATOR = """$plan = "pro"
$seats = [25]
$showModal = false
$company = ""
$email = ""
root = Stack([hero, selectorCard, summaryCard, contactCard, confirmModal])
hero = Callout("info", "Interactive Workspace Configurator", "Everything below uses live $state two-way bindings, @Round math, and form validation with zero LLM round trips.")
selectorCard = Card([CardHeader("1. Choose Plan & Capacity"), Stack([planCtrl, seatCtrl], "row")])
planCtrl = FormControl("Tier", OptionCards("plan", "single", [OptionCard("starter", "Starter", "$19 / seat"), OptionCard("pro", "Pro", "$45 / seat"), OptionCard("enterprise", "Enterprise", "$89 / seat")], null, "pro"))
seatCtrl = FormControl("Team Seats", Slider("seats", "discrete", 5, 250, 5, [25], "Seats", null, $seats))
rate = $plan == "enterprise" ? 89 : ($plan == "pro" ? 45 : 19)
annualTotal = $seats[0] * rate * 12
discount = $seats[0] >= 50 ? 0.15 : 0
netTotal = @Round(annualTotal * (1 - discount), 0)
summaryCard = Card([CardHeader("2. Live Pricing Estimate"), EntityList([{left: "Selected tier", right: $plan}, {left: "Seat count", right: "" + $seats[0] + " seats"}, {left: "Annual investment", right: "$" + netTotal, rightVariant: "number"}], "default", {left: "Line Item", right: "Value"}, {left: "Volume Discount", right: discount > 0 ? "15% applied" : "Add 50+ seats for 15% off"})])
contactCard = Form("quote", Buttons([submitBtn, previewBtn]), [compCtrl, emailCtrl, regionCtrl, addonCtrl])
compCtrl = FormControl("Company", Input("company", "Acme Corp", "text", {required: true, minLength: 2}, $company))
emailCtrl = FormControl("Work Email", Input("email", "you@company.com", "email", {required: true, email: true}, $email))
regionCtrl = FormControl("Deployment Region", Select("region", [SelectItem("us-east", "US East"), SelectItem("eu-central", "EU Frankfurt"), SelectItem("ap-south", "AP Mumbai")], null, {required: true}))
addonCtrl = FormControl("Security Add-ons", SwitchGroup("addons", [SwitchItem("sso", "SAML SSO", "sso", true), SwitchItem("audit", "Immutable Audit Log", "audit", false)]))
submitBtn = Button("Request Quote", Action([@Set($showModal, true), @ToAssistant("Quote configured")]), "primary")
previewBtn = Button("Reset Form", @Reset($company, $email, $seats), "secondary")
confirmModal = Modal("Quote Request Dispatched", $showModal, [TextContent("Prepared quote for " + $company + " (" + $email + ") at $" + netTotal + "/yr.", "default"), Button("Done", @Set($showModal, false), "primary")])
"""

SCENARIO_TOOL_WORKFLOW = """$sev = "all"
$targetId = "INC-104"
$note = ""
root = Stack([topBar, metrics, incidentList, ackForm])
topBar = Card([Stack([InlineHeader("Live Incident Queue", "Powered by Query() + Mutation() + @Run"), sevFilter], "row")])
sevFilter = Select("sev", [SelectItem("all", "All Severities"), SelectItem("p1", "P1 Critical"), SelectItem("p2", "P2 High")], null, null, $sev)
incidents = Query("list_incidents", {severity: $sev}, {items: []})
metrics = OverviewCardBlock([mOpen, mAck])
mOpen = OverviewCardItem("open", IconText(Icon("alert-circle"), "danger", "md", "Open Incidents", "Live from Query()"), MetricIndicatorInline("" + @Count(@Filter(incidents.items, "status", "==", "open")), "active"))
mAck = OverviewCardItem("ack", IconText(Icon("check-circle"), "success", "md", "Acknowledged", "Resolved or triaged"), MetricIndicatorInline("" + @Count(@Filter(incidents.items, "status", "==", "acknowledged")), "handled"))
incidentList = Card([CardHeader("Queue"), Table([Col("ID", incidents.items.id), Col("Service", incidents.items.service), Col("Severity", @Each(incidents.items, "i", Tag(i.severity, null, "sm", i.severity == "p1" ? "danger" : "warning"))), Col("Status", incidents.items.status)])])
ackMutation = Mutation("acknowledge_incident", {id: $targetId, note: $note})
ackForm = Form("ack", Buttons([ackBtn, refreshBtn]), [idCtrl, noteCtrl])
idCtrl = FormControl("Incident ID", Input("targetId", "INC-104", "text", {required: true}, $targetId))
noteCtrl = FormControl("Triage Note", TextArea("note", "Root cause identified...", 2, {required: true, minLength: 4}, $note))
ackBtn = Button("Acknowledge Incident", Action([@Run(ackMutation), @Run(incidents), @Reset($note)]), "primary")
refreshBtn = Button("Refresh Queue", @Run(incidents), "secondary")
"""

KITCHEN_SINK_82 = """$modalOpen = false
$calloutVisible = true
$ksPlan = "pro"
$ksSeats = [25]
root = Stack([titleCard, layoutTabs, dataTabs, chartsTabs, formsCard, modalDlg])
titleCard = Card([CardHeader("All 82 Standard OpenUI Components", "Native Streamlit widgets — zero iframes, zero React"), InlineHeader("Complete Coverage Showcase", "Every component in openuiLibrary rendered natively"), TextContent("Every single component from @openuidev/react-ui mapped to native Streamlit."), Callout("success", "100% Spec Parity", "59/59 OpenUI 1.0 conformance fixtures + 12/12 interaction cases passing.", $calloutVisible), TextCallout("info", "TextCallout", "Lightweight contextual tip."), TagBlock(["OpenUI 1.0", "Streamlit", "82 Components", "Streaming"], "md"), Separator()])
layoutTabs = Card([CardHeader("Layout, Content & Cards"), Tabs([TabItem("cards", "Card Blocks", [overviewBlk, snippets, contexts, composites, visuals]), TabItem("rich", "Content & Steps", [md, code, steps, acc, car, standaloneImg])])])
overviewBlk = OverviewCardBlock([OverviewCardItem("ov1", IconText(Icon("sparkles"), "info", "md", "Coverage", "Every standard widget"), MetricIndicatorInline("82 / 82", "verified live", {direction: "up", value: 100}))])
snippets = SnippetCardBlock([SnippetCardItem("s1", IconText(Icon("zap"), "info", "md", "Token Efficiency", "Up to 72.3% fewer bytes"), BoldText("number", "3.5x")), SnippetCardItem("s2", ImageText("https://picsum.photos/seed/oui1/120/120", "thumb", "Native Python", "Pure st.* widgets"), Text("text", "v1.0"))])
contexts = ContextCardBlock([ContextCardItem("c1", Tag("LIVE", Icon("flame"), "sm", "success"), "Progressive chunk streaming updates cards as tokens arrive.")])
composites = CompositeCardBlock([CompositeCardItem("cp1", ImageTextLarge("https://picsum.photos/seed/oui2/400/180", "banner", "OpenUI Streamlit", "Native Renderer"), [EntityList([{left: "Conformance", right: "71/71"}, {left: "Components", right: "82/82"}], "small")], {price: MetricIndicatorWithStrikethrough("$0", "MIT Open Source", "$99"), button: Button("Star Repo", @OpenUrl("https://github.com/thesysdev/openui"), "primary")})])
visuals = VisualCardBlock([VisualCardItem(BoldText("text", "Visual Card Item"), "v1", "https://picsum.photos/seed/oui3/400/200", Tag("Native", null, "sm", "info"), "Sample")])
standaloneImg = Image("Sample preview image", "https://picsum.photos/seed/ouiimg/600/200")
md = MarkDownRenderer("**Markdown** with `inline code` and native Streamlit formatting.", "card")
code = CodeBlock("python", "from openui_streamlit import render_openui\\nrender_openui(llm_response)")
steps = Steps([StepsItem("Parse", "Line-oriented AST + Pratt evaluator"), StepsItem("Render", "Native Streamlit containers, forms, and Plotly charts")])
acc = Accordion([AccordionItem("a1", "Expandable Details", [TextContent("AccordionItem rendered with st.expander"), ListBlock([ListItem("First Item", "Subtitle", null, "Inspect", @ToAssistant("Inspect first item"))], "number")])])
car = Carousel([[TextContent("Carousel Slide 1 — Native st.columns controls", "large")], [ImageBlock("https://picsum.photos/seed/oui4/600/240", "Carousel Slide 2")]])
dataTabs = Card([CardHeader("Tables, Lists & Galleries"), Tabs([TabItem("tbl", "Table & EditableTable", [tbl, edTbl]), TabItem("gal", "Images & Follow-ups", [gal, follow])])])
tbl = Table([Col("Component", ["Stack", "BarChart", "Form"]), Col("Category", ["Layout", "Charts", "Forms"]), Col("Coverage", [100, 100, 100], "number")])
edTbl = EditableTable("demo_ed", [{type: "text", key: "k", header: "Component"}, {type: "select", key: "s", header: "Status", options: [{value: "ready", label: "Ready"}, {value: "beta", label: "Beta"}]}], [{id: "r1", values: ["Modal", "ready"]}, {id: "r2", values: ["ScatterChart", "ready"]}])
gal = ImageGallery([{src: "https://picsum.photos/seed/g1/300/200", alt: "Gallery 1"}, {src: "https://picsum.photos/seed/g2/300/200", alt: "Gallery 2"}])
follow = ListBlock([ListItem("Generate an analytics dashboard", "Interactive @ToAssistant follow-up", null, "Run", @ToAssistant("Generate an analytics dashboard"))], "number")
chartsTabs = Card([CardHeader("All 13 Chart Components"), Tabs([TabItem("c2d", "2D Charts", [bChart, hBar, lChart, aChart]), TabItem("c1d", "Pie, Radar & Scatter", [pChart, radChart, rChart, sBar, scChart, slicePie])])])
bChart = BarChart(["Q1", "Q2", "Q3", "Q4"], [Series("Actual", [12, 18, 25, 31]), Series("Target", [10, 16, 22, 28])], "grouped", "Quarter", "Revenue")
hBar = HorizontalBarChart(["Python", "TypeScript", "Go"], [Series("Adoption", [92, 88, 74])], "grouped")
lChart = LineChart(["W1", "W2", "W3", "W4"], [Series("Latency ms", [45, 38, 29, 22])], "natural")
aChart = AreaChart(["W1", "W2", "W3", "W4"], [Series("Tokens/s", [120, 180, 240, 310])], "natural")
pChart = PieChart(["Cards", "Charts", "Forms"], [30, 13, 22], "donut")
radChart = RadarChart(["Spec", "Stream", "Code", "Tests", "DX"], [Series("Score", [100, 100, 98, 100, 96])])
rChart = RadialChart(["Parser", "Stream", "Charts", "Forms"], [100, 100, 100, 100])
sBar = SingleStackedBarChart(["Done", "In Progress", "Remaining"], [82, 0, 0])
scChart = ScatterChart([ScatterSeries("Builds", [Point(1, 5, 14), Point(2, 8, 20), Point(3, 12, 26)])], "Complexity", "Impact")
slicePie = Slice("Native Python", 82)
formsCard = Form("kitchen_form", Buttons([Button("Open Modal", @Set($modalOpen, true), "primary"), IconButton("info_btn", Icon("info"), @ToAssistant("Info clicked"), "secondary")]), [Label("All Input, Selection & Binding Widgets"), FormControl("Label + Input", Input("demo_in", "Enter text", "text", {required: true})), FormControl("TextArea", TextArea("demo_ta", "Multiline...", 2)), FormControl("Select", Select("demo_sel", [SelectItem("py", "Python"), SelectItem("st", "Streamlit")], null, null)), FormControl("DatePicker", DatePicker("demo_dt", "single")), FormControl("Slider", Slider("demo_sl", "discrete", 5, 100, 5, [25], "units", null, $ksSeats)), FormControl("OptionCards", OptionCards("demo_opt", "single", [OptionCard("pro", "Pro", "Recommended"), OptionCard("team", "Team", "Multi-seat")], null, $ksPlan)), FormControl("CheckBoxes", CheckBoxGroup("demo_chk", [CheckBoxItem("Enable streaming", "Chunked live render", "stream", true)])), FormControl("Switches", SwitchGroup("demo_sw", [SwitchItem("live", "Live Reload", "live", true)])), FormControl("Radio", RadioGroup("demo_rad", [RadioItem("Fast", "Low latency", "fast"), RadioItem("Full", "Rich widgets", "full")], "full")), FormControl("Chips", Chips("demo_chips", "multiple", [ChipItem("py", "Python"), ChipItem("st", "Streamlit")], null, ["py", "st"]))])
modalDlg = Modal("Native st.dialog Modal", $modalOpen, [TextContent("Opened via @Set($modalOpen, true)!", "default")])
"""

SCENARIO_EXEC_CLOSE = """$case = "base"
root = Stack([hero, controls, kpis, boardGrid, varianceCard])
hero = Card([CardHeader("Executive Financial Close", "Grouped stackGroups bars, 180-deg semiCircular donut, bubble scatter & reactive scenario math")], "sunk")
controls = Card([FormControl("Forecast Case", RadioGroup("case", [RadioItem("Downside (0.85x)", "Conservative close", "down"), RadioItem("Base Plan (1.0x)", "Board operating plan", "base"), RadioItem("Upside (1.18x)", "Beat & raise case", "up")], "base", null, $case))], "card")
mult = $case == "up" ? 1.18 : ($case == "down" ? 0.85 : 1.0)
arrVal = @Round(1480 * mult, 0)
costVal = @Round(410 * ($case == "up" ? 1.05 : 1.0), 0)
marginPct = @Round(((arrVal - costVal) / arrVal) * 100, 1)
kpis = OverviewCardBlock([kArr, kCost, kMargin])
kArr = OverviewCardItem("arr", IconText(Icon("dollar-sign"), "inverted", "md", "Quarterly Bookings", "USD ($k) live case"), MetricIndicatorInline("$" + arrVal + "k", $case + " case", {direction: $case == "down" ? "down" : "up", value: $case == "up" ? 18 : ($case == "down" ? 15 : 9)}))
kCost = OverviewCardItem("cost", IconText(Icon("layers"), "warning", "md", "Operating Spend", "Infra + R&D + GTM"), MetricIndicatorInline("$" + costVal + "k", "vs $420k budget", {direction: "down", value: 2.4}))
kMargin = OverviewCardItem("margin", IconText(Icon("shield-check"), "success", "md", "Contribution Margin", "Live @Round formula"), MetricIndicatorInline("" + marginPct + "%", "target 70%+", {direction: marginPct >= 70 ? "up" : "down", value: marginPct}))
boardGrid = Card([CardHeader("Revenue vs Spend & Capital Allocation", "Native Plotly stackGroups + semiCircular PieChart + 3D Bubble Scatter"), Tabs([TabItem("stack", "Grouped Stacked Bar", [stackChart]), TabItem("semi", "180° Allocation Gauge", [semiPie, allocBar]), TabItem("bubble", "ARR Bubble Matrix", [bubbleChart])])])
stackChart = BarChart(["Q1", "Q2", "Q3", "Q4"], [Series("Core", [820, 910, 1020, @Round(1140 * mult, 0)]), Series("Expansion", [140, 190, 260, @Round(340 * mult, 0)]), Series("Infra", [110, 118, 126, 134]), Series("R&D", [240, 252, 264, 276])], "grouped", "Quarter", "USD ($k)", 320, {Core: "Revenue", Expansion: "Revenue", Infra: "Cost", "R&D": "Cost"})
semiPie = PieChart(["R&D", "GTM", "Cloud Infra", "G&A"], [276, 195, 134, 88], "donut", "semiCircular")
allocBar = SingleStackedBarChart(["Approved", "Pending CFO", "Reserved"], [72, 18, 10])
bubbleChart = ScatterChart([ScatterSeries("Enterprise Cohorts", [Point(22, 84, 180), Point(38, 92, 420), Point(54, 96, 680)]), ScatterSeries("Growth Cohorts", [Point(18, 72, 110), Point(31, 79, 240)])], "Payback Efficiency", "Net Retention %")
varianceCard = Card([CardHeader("Close Sign-Off Ledger", "Editable variance tracker"), EditableTable("cfo_close", [{type: "text", key: "line", header: "Line Item"}, {type: "number", key: "delta", header: "Delta ($k)"}, {type: "select", key: "state", header: "Approval", options: [{value: "approved", label: "Approved"}, {value: "review", label: "In Review"}]}], [{id: "l1", values: ["Enterprise Renewals", 142, "approved"]}, {id: "l2", values: ["GPU Inference Spend", -28, "review"]}, {id: "l3", values: ["APAC Expansion", 64, "approved"]}])])
"""

PATCH_BASE = """root = Card([header, kpiRow, revChart])
header = CardHeader("Weekly Product Metrics", "Q4 Live Snapshot")
kpiRow = Stack([kpi1, kpi2], "row")
kpi1 = OverviewCardBlock([OverviewCardItem("u", IconText(Icon("users"), "info", "md", "Weekly Active", "Users"), MetricIndicatorInline("12,400", "+9%", {direction: "up", value: 9}))])
kpi2 = OverviewCardBlock([OverviewCardItem("r", IconText(Icon("dollar-sign"), "success", "md", "Net Revenue", "USD"), MetricIndicatorInline("$64,100", "+12%", {direction: "up", value: 12}))])
revChart = BarChart(["Mon", "Tue", "Wed", "Thu", "Fri"], [Series("Signups", [140, 185, 210, 198, 245])])
"""

PATCH_UPDATE = """header = CardHeader("Weekly Product Metrics (Patched!)", "Switched to LineChart + added P95 KPI")
kpiRow = Stack([kpi1, kpi2, kpi3], "row")
kpi3 = OverviewCardBlock([OverviewCardItem("p", IconText(Icon("zap"), "warning", "md", "P95 Latency", "ms"), MetricIndicatorInline("42ms", "-18%", {direction: "down", value: 18}))])
revChart = LineChart(["Mon", "Tue", "Wed", "Thu", "Fri"], [Series("Signups", [140, 185, 210, 198, 245]), Series("Activated", [98, 134, 160, 152, 196])], "natural")
"""
