// Lightweight interaction checks; no network or external Node packages required.
const fs=require('fs'),vm=require('vm'),assert=require('assert').strict;
const path=require('path');
const root=path.resolve(__dirname,'..');
function inlineScript(relativePath){
 const html=fs.readFileSync(path.join(root,relativePath),'utf8');
 return html.match(/<script>([\s\S]*?)<\/script>/)[1];
}
class El{
 constructor(tag='div'){this.tag=tag;this.children=[];this.events={};this.style={setProperty(){}};this.value='';this.checked=false;}
 appendChild(el){this.children.push(el);return el}
 replaceChildren(...els){this.children=els;if(this.tag==='select') this.value=els[0]?.value||''}
 addEventListener(n,f){this.events[n]=f}
 async fire(n){return this.events[n]?.call(this)}
}
const ids=['trip-history','history-info','route-info','vehicle-list','update-info','zones-info','visits-body','visits-info','gps-test-enabled','gps-test-token'];
const elements=new Map(ids.map(id=>[id,new El(id==='trip-history'?'select':'div')]));
const map={layers:new Set(),events:{},panes:{},fits:0,on(n,fn){this.events[n]=fn;return this},setView(){return this},fitBounds(){this.fits++;return this},hasLayer(l){return this.layers.has(l)},removeLayer(l){this.layers.delete(l);return this},createPane(n){this.panes[n]={style:{}};return this.panes[n]},getPane(n){return this.panes[n]}};
function layer(type,position,opts){
 return {type,position,opts,children:[],target:null,
  addTo(target){this.target=target;if(target===map)map.layers.add(this);else target.children.push(this);return this},
  remove(){if(this.target===map)map.layers.delete(this);return this},
  bindPopup(p){this.popup=p;return this},bindTooltip(p){this.tooltip=p;return this},openPopup(){return this},
  setPopupContent(p){this.popup=p;return this},setIcon(i){this.icon=i;return this},
  setLatLng(p){this.position=p;return this},getLatLng(){return this.position},bringToFront(){return this},
  clearLayers(){this.children=[];return this},getBounds(){return {isValid(){return true}}}
 }
}
const date='2026-12-17T00:00:00Z';
const vehicles=[{id:1,name:'Truck',registration_number:'TEST',temperature:5,status:'normal',latitude:53.9,longitude:27.5,gps_online:true,gps_last_seen_at:date,trip_id:1,origin:'Минск',destination:'Брест',current_geofences:['Склад']}];
const trips=[{id:1,is_finished:false,vehicle_name:'Truck',origin:'Минск',destination:'Брест',started_at:date},{id:2,is_finished:true,vehicle_name:'Truck',origin:'Гродно',destination:'Минск',started_at:date}];
const zone={id:1,name:'Склад',latitude:53.9,longitude:27.5,radius_m:100};
const visit={...zone,entered_at:date,exited_at:date,duration_seconds:42,status:'exit'};
const calls=[],errors=[];
const ctx=vm.createContext({
 document:{createElement:t=>new El(t),getElementById:id=>elements.get(id)},
 L:{map:()=>map,tileLayer:()=>layer('tile'),marker:(p,o)=>layer('truck',p,o),circleMarker:(p,o)=>layer('point',p,o),
 circle:(p,o)=>layer('zone',p,o),layerGroup:()=>layer('group'),divIcon:x=>x,
 geoJSON:(g,o)=>layer('route',g,o),DomEvent:{disableClickPropagation(){}}},
 Option:function(text,value){this.text=text;this.value=value;},
 fetch:async url=>{calls.push(url);let data=url.endsWith('/vehicles/')?vehicles:url.endsWith('/trips/')?trips:
  url.endsWith('/geofences/')?[zone]:{geometry:{type:'LineString',coordinates:[[27.5,53.9],[27.6,54]]},point_count:2,distance_km:10,
  incidents:[{latitude:53.9,longitude:27.5,temperature:10,reason:'test',created_at:date}],geofence_visits:[visit]};return {ok:true,json:async()=>data}},
 setTimeout(){},console:{error:e=>errors.push(e)}
});
(async()=>{
 vm.runInContext(inlineScript('transport/templates/transport/dashboard.html'),ctx);
 await new Promise(setImmediate);
 const select=elements.get('trip-history');
 assert.equal(select.children.length,2);
 assert.equal(select.children[1].value,'2');
 assert(map.hasLayer(vm.runInContext('markers.get(1)',ctx)));
 assert.equal(vm.runInContext('zoneLayer.children.length',ctx),1);
 assert.equal(elements.get('visits-body').children.length,1);
 assert.equal(vm.runInContext('displayedTripId',ctx),1);
 map.events.click({latlng:{lat:53.9,lng:27.5}});
 assert(vm.runInContext('testPoint === null',ctx));
 elements.get('gps-test-enabled').checked=true;
 elements.get('gps-test-token').value='example_token';
 map.events.click({latlng:{lat:53.9,lng:27.5}});
 assert(vm.runInContext('testPoint !== null',ctx));
 assert(JSON.parse(vm.runInContext('testPoint.popup.value',ctx)).token==='example_token');
 select.value='2';await select.fire('change');
 assert.equal(vm.runInContext('historyTripId',ctx),2);
 assert(!map.hasLayer(vm.runInContext('markers.get(1)',ctx)));
 assert(vm.runInContext('testPoint === null',ctx));
 assert.equal(vm.runInContext('routeLayer.children.length',ctx),1);
 assert.match(elements.get('route-info').textContent,/Архивный рейс/);
 assert.match(elements.get('zones-info').textContent,/Исторические зоны/);
 const routeCalls=calls.filter(u=>u.includes('trajectory')).length;
 await vm.runInContext('refresh()',ctx);
 assert.equal(calls.filter(u=>u.includes('trajectory')).length,routeCalls);
 assert.equal(vm.runInContext('displayedTripId',ctx),2);
 await select.fire('focus');
 assert.equal(select.value,'2');
 select.value='';await select.fire('change');
 assert.equal(vm.runInContext('displayedTripId',ctx),1);
 assert(map.hasLayer(vm.runInContext('markers.get(1)',ctx)));
 select.value='2';await select.fire('change');
 await elements.get('vehicle-list').children[0].fire('click');
 await new Promise(setImmediate);
 assert.equal(select.value,'');
 assert.equal(vm.runInContext('historyTripId',ctx),null);
 assert.equal(vm.runInContext('displayedTripId',ctx),1);
 assert(map.hasLayer(vm.runInContext('markers.get(1)',ctx)));
 assert.equal(errors.length,0);
 const inv=new Map(['search','location-filter','expiration-filter','inventory-info','inventory-body'].map(id=>[id,new El()]));
 const entries=[
 {name:'Тест А',batch_number:'001',quantity:1,refrigerator_name:'Склад',location:'warehouse',vehicle_name:null,expiration_date:'2026-12-31',days_remaining:14,expiration_status:'soon'},
 {name:'Тест Б',batch_number:'002',quantity:null,refrigerator_name:'Truck',location:'transport',vehicle_name:'Truck',expiration_date:'2026-12-01',days_remaining:-16,expiration_status:'expired'}];
 const invCtx=vm.createContext({document:{getElementById:id=>inv.get(id),createElement:t=>new El(t)},
 fetch:async()=>({ok:true,json:async()=>entries}),console:{error:e=>errors.push(e)},setTimeout(){}});
 vm.runInContext(inlineScript('warehouse/templates/warehouse/medications.html'),invCtx);
 await new Promise(setImmediate);
 assert.equal(inv.get('inventory-body').children.length,2);
 inv.get('location-filter').value='transport';await inv.get('location-filter').fire('change');
 assert.equal(inv.get('inventory-body').children[0].children[0].textContent,'Тест Б');
 inv.get('expiration-filter').value='soon';await inv.get('expiration-filter').fire('change');
 assert.equal(inv.get('inventory-body').children[0].children[0].textContent,'Партии не найдены');
 inv.get('location-filter').value='';inv.get('expiration-filter').value='';inv.get('search').value='001';await inv.get('search').fire('input');
 assert.equal(inv.get('inventory-body').children[0].children[0].textContent,'Тест А');
 assert.equal(errors.length,0);
 console.log('Frontend logic checks passed (mock DOM / Leaflet / API): live/archived routes, geofence visits, test coordinates, current markers, medicine search and filters.');
})().catch(err=>{console.error(err);process.exit(1)});
