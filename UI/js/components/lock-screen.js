function setLockedChromeState(locked){
const btnShrink=document.getElementById("btnShrink")
if(btnShrink)btnShrink.disabled=locked
// Terminal output is not read while locked (the bridge refuses it too); polling resumes after unlock.
if(typeof termSetLockPaused==="function")termSetLockPaused(locked)
}
let lockScreenToken=0
const LOCK_SHORT_PASSWORD_TEXT="Your password is short. Anyone who copies your Data folder could guess it. Change it in Settings > Security."
function lockOpenPasswordSettings(){
if(typeof openSettingsTab==="function")openSettingsTab("security",{focus:"#setPinBtn"})
}
function lockShowShortPasswordWarning(){
if(typeof bridgeCall!=="function")return Promise.resolve(false)
return bridgeCall("security.short_password_warning").then((short)=>{
if(short!==true||typeof showToast!=="function")return false
showToast(LOCK_SHORT_PASSWORD_TEXT,"error",undefined,{action:{label:"Change password",onClick:lockOpenPasswordSettings}})
return true
}).catch(()=>false)
}
function showLockScreen(onUnlock){
const token=++lockScreenToken
const overlay=document.getElementById("lockOverlay")
const errEl=document.getElementById("lockError")
const titleEl=document.getElementById("lockTitle")
const subEl=document.getElementById("lockSubtitle")
const oldInput=document.getElementById("lockPinInput")
const input=oldInput.cloneNode(true)
oldInput.replaceWith(input)
const oldSubmit=document.getElementById("lockSubmitBtn")
const submit=oldSubmit.cloneNode(true)
oldSubmit.replaceWith(submit)
let done=false
function showError(msg){errEl.textContent=msg;errEl.classList.remove("hidden")}
function finish(){
if(done)return
done=true
overlay.classList.add("hidden")
setLockedChromeState(false)
input.value=""
onUnlock()
}
// Fail closed: the overlay goes up before we know anything, and only a successful status (no PIN) or a successful unlock takes it down.
overlay.classList.remove("hidden")
setLockedChromeState(true)
titleEl.textContent="LOYA NG is locked"
input.placeholder="Enter password"
submit.textContent="Unlock"
function attempt(){
if(done)return
const pin=input.value
errEl.classList.add("hidden")
submit.disabled=true
bridgeCall("security.unlock",[pin]).then(()=>{finish();lockShowShortPasswordWarning()}).catch((err)=>{
showError(err&&err.message?err.message:"Unlock failed")
input.value=""
input.focus()
}).finally(()=>{submit.disabled=false})
}
submit.addEventListener("click",attempt)
input.addEventListener("keydown",(e)=>{if(e.key==="Enter")attempt()})
input.focus()
function check(tries){
bridgeCall("security.status").then((st)=>{
if(done||token!==lockScreenToken)return
if(!st.pin_set){finish();return}
errEl.classList.add("hidden")
if(subEl)subEl.textContent=st.enc_enabled?"Enter your password to unlock the encrypted database.":"Enter your password to open LOYA NG."
if(st.lockout_seconds)showError(`Too many wrong passwords. Try again in ${st.lockout_seconds} second(s).`)
}).catch(()=>{
if(done||token!==lockScreenToken)return
showError("Could not read the lock state. Enter your password to continue.")
if(tries<5)setTimeout(()=>check(tries+1),1500)
})
}
check(0)
}
