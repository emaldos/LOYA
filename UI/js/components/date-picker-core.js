const LoyaDatePickerCore=(function(){
const MONTHS=["January","February","March","April","May","June","July","August","September","October","November","December"]
const WEEKDAYS=["Sun","Mon","Tue","Wed","Thu","Fri","Sat"]
const YEAR_MIN=1000
const YEAR_MAX=9999
function daysInMonth(year,month){return new Date(Date.UTC(year,month+1,0)).getUTCDate()}
function parse(text){
const match=/^(\d{4,})-(\d{2})-(\d{2})$/.exec(String(text||"").trim())
if(!match)return null
const year=Number(match[1]),month=Number(match[2])-1,day=Number(match[3])
if(year<YEAR_MIN||year>YEAR_MAX||month<0||month>11||day<1||day>daysInMonth(year,month))return null
return {year,month,day}
}
function pad(value,size){return String(value).padStart(size,"0")}
function format(date){return date?pad(date.year,4)+"-"+pad(date.month+1,2)+"-"+pad(date.day,2):""}
function fromTime(time){const when=new Date(time);return {year:when.getFullYear(),month:when.getMonth(),day:when.getDate()}}
function compare(first,second){return first.year-second.year||first.month-second.month||first.day-second.day}
function same(first,second){return !!first&&!!second&&compare(first,second)===0}
function addDays(date,count){
const moved=new Date(Date.UTC(date.year,date.month,date.day+count))
return {year:moved.getUTCFullYear(),month:moved.getUTCMonth(),day:moved.getUTCDate()}
}
function addMonths(date,count){
const total=date.year*12+date.month+count
const year=Math.floor(total/12),month=total-year*12
return {year,month,day:Math.min(date.day,daysInMonth(year,month))}
}
function weekday(date){return new Date(Date.UTC(date.year,date.month,date.day)).getUTCDay()}
function allowed(date,limits){
const bounds=limits||{}
const low=parse(bounds.min),high=parse(bounds.max)
if(date.year<YEAR_MIN||date.year>YEAR_MAX)return false
if(low&&compare(date,low)<0)return false
if(high&&compare(date,high)>0)return false
return true
}
function clampInto(date,limits){
const bounds=limits||{}
const low=parse(bounds.min),high=parse(bounds.max)
if(low&&compare(date,low)<0)return low
if(high&&compare(date,high)>0)return high
return date
}
function grid(year,month){
const first={year,month,day:1}
const start=addDays(first,-weekday(first))
const cells=[]
for(let index=0;index<42;index++){const date=addDays(start,index);cells.push({year:date.year,month:date.month,day:date.day,outside:date.month!==month||date.year!==year})}
return cells
}
function moveByKey(date,key,shift){
if(key==="ArrowLeft")return addDays(date,-1)
if(key==="ArrowRight")return addDays(date,1)
if(key==="ArrowUp")return addDays(date,-7)
if(key==="ArrowDown")return addDays(date,7)
if(key==="Home")return addDays(date,-weekday(date))
if(key==="End")return addDays(date,6-weekday(date))
if(key==="PageUp")return addMonths(date,shift?-12:-1)
if(key==="PageDown")return addMonths(date,shift?12:1)
return null
}
function monthLabel(month){return MONTHS[((month%12)+12)%12]}
function longLabel(date){return WEEKDAYS[weekday(date)]+" "+date.day+" "+monthLabel(date.month)+" "+date.year}
return {MONTHS,WEEKDAYS,daysInMonth,parse,format,fromTime,compare,same,addDays,addMonths,weekday,allowed,clampInto,grid,moveByKey,monthLabel,longLabel}
})()
if(typeof module!=="undefined"&&module.exports)module.exports=LoyaDatePickerCore
