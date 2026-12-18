/* Account bridge: guest favorites stay on this device; signed-in favorites live on the server. */
(function(){
  'use strict';
  var state={user:null},error='',ready,chain=Promise.resolve();
  var canonical=function(id){return (window.UM_MODEL_ALIASES||{})[id]||id;};
  function read(key){try{return JSON.parse(localStorage.getItem(key)||'[]');}catch(_){return [];}}
  function write(key,value){try{localStorage.setItem(key,JSON.stringify(value));}catch(_){}}
  var guests=read('um-guest-favorites');
  if(!Array.isArray(guests))guests=[];
  var legacy=read('um-favorites');
  if(Array.isArray(legacy))guests=guests.concat(legacy);
  guests=Array.from(new Set(guests.filter(function(x){return typeof x==='string';}).map(canonical)));
  write('um-guest-favorites',guests);try{localStorage.removeItem('um-favorites');}catch(_){}
  function emit(){document.dispatchEvent(new CustomEvent('um:account-change'));}
  async function request(path,data){
    var options={credentials:'same-origin',cache:'no-store',headers:{}};
    if(data!==undefined){options.method='POST';options.headers={'Content-Type':'application/json','X-CSRF-Token':state.csrf||''};options.body=JSON.stringify(data);}
    var response;
    try{response=await fetch('/api/account'+path,options);}catch(_){throw new Error('Кабинет временно недоступен. Попробуйте ещё раз.');}
    var result;try{result=await response.json();}catch(_){throw new Error('Кабинет временно недоступен. Попробуйте ещё раз.');}
    if(!response.ok){if(response.status===401&&state.user){state={user:null};emit();}throw new Error(result.error||'Не удалось сохранить изменения.');}
    return result;
  }
  async function refresh(){try{var incoming=await request('/me');var changed=JSON.stringify(incoming)!==JSON.stringify(state)||error;state=incoming;error='';if(!changed)return state;}catch(e){error=e.message;}emit();return state;}
  async function mutate(path,data){var result=await request(path,data);if(Object.prototype.hasOwnProperty.call(result,'user')){state=result;emit();}if(channel)channel.postMessage('changed');return result;}
  function favorites(){return state.user?(state.favorites||[]):guests;}
  function toggle(id){
    var operation=chain.then(async function(){await ready;id=canonical(id);var saved=!favorites().includes(id);
      if(state.user)await mutate('/favorites/set',{modelId:id,saved:saved});
      else{if(error)throw new Error(error);guests=saved?guests.concat(id):guests.filter(function(x){return x!==id;});write('um-guest-favorites',guests);emit();}
      return saved;
    });chain=operation.catch(function(){});return operation;
  }
  async function signedIn(){await ready;if(state.user)return true;location.href='/account.html?next='+encodeURIComponent(location.pathname+location.search+location.hash);return false;}
  async function authenticate(path,data){await mutate(path,data);if(guests.length){await mutate('/favorites/merge',{ids:guests.slice(0,500)});guests=[];write('um-guest-favorites',guests);emit();}return state;}
  window.UM_ACCOUNT={request:request,mutate:mutate,refresh:refresh,authenticate:authenticate,toggleFavorite:toggle,favorites:favorites,requireLogin:signedIn,get state(){return state;},get error(){return error;}};
  ready=refresh();window.UM_ACCOUNT.ready=ready;
  window.addEventListener('pageshow',function(e){if(e.persisted)refresh();});
  document.addEventListener('visibilitychange',function(){if(document.visibilityState==='visible')refresh();});
  window.addEventListener('storage',function(e){if(e.key==='um-guest-favorites'&&!state.user){var value=read(e.key);guests=Array.isArray(value)?value:[];emit();}});
  var channel=typeof BroadcastChannel==='function'?new BroadcastChannel('um-account'):null;
  if(channel)channel.onmessage=function(){refresh();};
})();
