const path=require("path"),fs=require("fs")
const ROOT=path.join(__dirname,"..","..")
const read=(...parts)=>fs.readFileSync(path.join(ROOT,...parts),"utf8")
let passed=0,failed=0
function check(name,ok){if(ok)passed++;else{failed++;console.log("    FAIL: "+name)}}
const html=read("UI","pages","settings.html")
const css=read("UI","css","pages","settings.css")
const grid=html.slice(html.indexOf('<div class="set-ie-grid">'),html.indexOf('<div class="set-box glass-panel rpt-x-defaults-box">'))
check("five cards in the grid",(grid.match(/class="set-box glass-panel set-ie-card"/g)||[]).length===5)
check("card order: Build Report, Report Statistics, Templates, Reports, Profiles Projects and Tools",JSON.stringify([...grid.matchAll(/<div class="set-box-title">([^<]+)<\/div>/g)].map((m)=>m[1]))===JSON.stringify(["Build Report","Report Statistics","Templates","Reports","Profiles, Projects and Tools"]))
check("six column grid",css.includes(".set-ie-grid{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:14px;margin-top:14px}"))
check("first row: three cards of two columns",css.includes(".set-ie-grid>.set-ie-card{grid-column:span 2}"))
check("second row: two cards of three columns",css.includes(".set-ie-grid>.set-ie-card:nth-child(n+4){grid-column:span 3}"))
check("narrow windows: two columns, the last card full width",css.includes("@media (max-width:1100px){.set-ie-grid{grid-template-columns:repeat(2,minmax(0,1fr))}"))
check("very narrow windows: one column",css.includes("@media (max-width:700px){.set-ie-grid{grid-template-columns:minmax(0,1fr)}"))
check("no auto-fit row that squeezes all five cards",!/\.set-ie-grid\{[^}]*auto-fit/.test(css))
console.log((failed?"FAIL":"PASS")+" settings_import_export_layout: "+passed+" passed, "+failed+" failed")
process.exitCode=failed?1:0
