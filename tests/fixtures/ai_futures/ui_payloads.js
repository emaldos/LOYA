const fs=require("fs")
const path=require("path")
const A=require(path.resolve(__dirname,"..","..","..","UI","js","components","ai-futures.js"))
const catalog=JSON.parse(fs.readFileSync(process.argv[2],"utf8"))
const scenarios={}
const add=(name,change)=>{const form=A.aifDefaultForm(catalog);change(form);scenarios[name]=A.aifSettingsPayload(form,catalog)}
add("default",()=>{})
A.AIF_PURPOSES.filter((purpose)=>purpose.profiles).forEach((purpose)=>add("purpose "+purpose.id,(form)=>A.aifApplyPurpose(form,purpose.id,catalog)))
add("every eligible source",(form)=>A.aifSelectEligible(form,catalog))
add("review sources",(form)=>{A.aifSetIncludeReview(form,true,catalog);catalog.sources.filter((source)=>source.opt_in).forEach((source)=>A.aifToggleSource(form,source.key,true,catalog))})
add("complete with options",(form)=>{A.aifApplyPurpose(form,"complete",catalog);A.aifSelectEligible(form,catalog);form.cve.scope="referenced";form.cve.watchlist=true;form.cve.products="apache tomcat, openssl";form.cve.from="2020-01-01";form.cve.to="2024-12-31";catalog.licenses.slice(-1).forEach((license)=>A.aifToggleLicense(form,license.id,true));form.evidence_max_chars="5000";catalog.profiles.forEach((profile)=>{if(profile.id==="complete")return;profile.optional_formats.forEach((entry)=>A.aifToggleNested(form,"optional_formats",profile.id,entry.format,true));profile.frameworks.forEach((framework)=>A.aifToggleNested(form,"frameworks",profile.id,framework.id,true))});form.sft.include_system=true;form.sft.system_prompt="You are a careful penetration tester.";form.cpt.text_format="plain";form.cpt.min_tokens="16";form.cpt.txt=false;form.chunk.mode="token";form.chunk.tokens="1000";form.chunk.overlap="200";form.split.train="70";form.split.validation="15";form.split.test="15";form.split.seed="7";form.include_utilities=true;form.limits.max_rows="1000";form.output.mode="zip"})
add("selected CVEs encrypted",(form)=>{A.aifToggleProfile(form,"vulnerability",true);A.aifToggleSource(form,"db:CveRecords",true,catalog);form.cve.scope="selected";form.cve.ids="cve-2024-1234, CVE-2023-4567";form.output.mode="encrypted";form.dataset_key="client.a:2026";form.dataset_name="Acme web";form.dataset_version="1.2.0";form.base_version="1.1.0"})
const roundTrip={}
Object.keys(scenarios).forEach((name)=>{roundTrip[name]=A.aifSettingsPayload(A.aifFormFromSettings(scenarios[name],catalog),catalog)})
process.stdout.write(JSON.stringify({scenarios,roundTrip}))
