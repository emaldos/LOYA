const PASSWORD_STRONG_LENGTH=14
const PASSWORD_OKAY_LENGTH=10
const PASSWORD_LEAK_CHECK_DELAY_MS=600
const PASSWORD_LEAK_WARNING="This password is in the rockyou list of leaked passwords. Attackers try it first; pick something stronger."
const PASSWORD_STRENGTH_TEXT={weak:"Weak",okay:"Okay",strong:"Strong"}
function passwordCharacterClasses(text){
const value=String(text||"")
return [/[a-z]/,/[A-Z]/,/[0-9]/,/[^A-Za-z0-9]/].filter((pattern)=>pattern.test(value)).length
}
function passwordStrength(text,leaked){
const value=String(text||"")
const length=Array.from(value).length
const digitsOnly=/^[0-9]+$/.test(value)
let level="weak"
let advice="Use 10 or more characters and mix letters, digits and symbols."
if(!length)advice="Type a password."
else if(leaked)advice="Attackers try leaked passwords first."
else if(digitsOnly)advice="Digits only are quick to guess. Add letters and symbols."
else if(length>=PASSWORD_STRONG_LENGTH){level="strong";advice="Long passwords are the hardest to guess."}
else if(length>=PASSWORD_OKAY_LENGTH&&passwordCharacterClasses(value)>=2){level="okay";advice="14 or more characters makes it strong."}
return {level,label:PASSWORD_STRENGTH_TEXT[level],advice}
}
function passwordHintMarkup(prefix){
return `<div class="set-password-strength" id="${prefix}Strength" data-level="weak" aria-live="polite"><span class="set-password-meter" aria-hidden="true"><span></span><span></span><span></span></span><span class="set-password-strength-text" id="${prefix}StrengthText"></span></div><div class="set-password-leak hidden" id="${prefix}Leak" role="alert"></div>`
}
function passwordLeakLookup(value){
if(typeof bridgeCall!=="function")return Promise.resolve({in_list:false,source:"built-in"})
return bridgeCall("security.password_leak_check",[value])
}
function passwordHintWatch(input,root,prefix,options){
const settings=options||{}
const lookup=settings.lookup||passwordLeakLookup
const delay=settings.delayMs===undefined?PASSWORD_LEAK_CHECK_DELAY_MS:settings.delayMs
const strengthElement=root.querySelector("#"+prefix+"Strength")
const textElement=root.querySelector("#"+prefix+"StrengthText")
const leakElement=root.querySelector("#"+prefix+"Leak")
const state={version:0,checkedVersion:-1,leaked:false,timer:null}
function render(){
const result=passwordStrength(input.value,state.leaked)
strengthElement.dataset.level=result.level
textElement.textContent=input.value?`${result.label}. ${result.advice}`:"Strength shows as you type."
leakElement.textContent=state.leaked?PASSWORD_LEAK_WARNING:""
leakElement.classList.toggle("hidden",!state.leaked)
}
function check(){
clearTimeout(state.timer)
const version=state.version
if(state.checkedVersion===version)return Promise.resolve(state.leaked)
if(!input.value){state.checkedVersion=version;state.leaked=false;render();return Promise.resolve(false)}
return Promise.resolve().then(()=>lookup(input.value)).then((result)=>{
if(version!==state.version)return false
state.checkedVersion=version
state.leaked=!!(result&&result.in_list)
render()
return state.leaked
}).catch(()=>false)
}
input.addEventListener("input",()=>{
state.version++
state.leaked=false
render()
clearTimeout(state.timer)
state.timer=setTimeout(check,delay)
})
render()
return {check,render,isLeakShown:()=>state.leaked&&state.checkedVersion===state.version,stop:()=>clearTimeout(state.timer)}
}
if(typeof module!=="undefined"&&module.exports)module.exports={passwordStrength,passwordCharacterClasses,passwordHintMarkup,passwordHintWatch,PASSWORD_LEAK_WARNING}
