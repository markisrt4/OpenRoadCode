/* SPDX-License-Identifier: MIT */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const test = require('node:test');
const source = fs.readFileSync(path.join(__dirname, '../viewer.js'), 'utf8');
function section(first,last) {
  const start=source.indexOf(first), end=source.indexOf(last,start);
  assert.ok(start>=0 && end>start);
  return source.slice(start,end);
}

test('resolution adapts within bounds only during sustained flight', () => {
  let now=0, render, requests=0;
  const window={};
  const viewer={resolutionScale:1,scene:{
    postRender:{addEventListener(fn){render=fn;}},
    requestRender(){requests++;}
  }};
  const context=vm.createContext({window,viewer,performance:{now:()=>now}});
  vm.runInContext(section('    let flightActive = false;', "    window.ORCViewerStage = 'local-layers';"),context);
  function frames(count,interval) {
    for(let i=0;i<count;i++){now+=interval;render();}
  }
  frames(300,50);
  assert.equal(viewer.resolutionScale,1);
  vm.runInContext('flightActive = true;',context);
  frames(100,50);
  assert.equal(viewer.resolutionScale,.875);
  frames(110,50);
  assert.equal(viewer.resolutionScale,.75);
  frames(200,50);
  assert.equal(viewer.resolutionScale,.75);
  frames(1,1000);
  assert.equal(window.ORCRenderDiagnostics().frame_interval_ms,null);
  frames(300,16);
  assert.equal(viewer.resolutionScale,.875);
  frames(400,16);
  assert.equal(viewer.resolutionScale,1);
  assert.equal(requests,4);
  assert.equal(window.ORCRenderDiagnostics().target_frame_rate,60);
});

test('hover picking coalesces positions and cancels pending work on pagehide', () => {
  let move, pending, hide, cancelled=0;
  const picks=[], focused=[];
  const window={
    requestAnimationFrame(fn){pending=fn;return 0;},
    cancelAnimationFrame(id){assert.equal(id,0);pending=null;cancelled++;},
    addEventListener(name,fn){assert.equal(name,'pagehide');hide=fn;}
  };
  const viewer={
    screenSpaceEventHandler:{setInputAction(fn){move=fn;}},
    scene:{pick(position){picks.push(position.x);return {id:{id:'poi'}};}},
    isDestroyed:()=>false
  };
  const C={Cartesian2:{clone:(p,out)=>Object.assign(out||{},p)},ScreenSpaceEventType:{MOUSE_MOVE:1}};
  vm.runInNewContext(section('    let hoverFrame = null;', '    routeOverlay=window.ORCRouteOverlay'),{
    window,viewer,C,closing:false,poiOverlay:{focus:id=>focused.push(id)}
  });
  move({endPosition:{x:1}});
  const first=pending;
  move({endPosition:{x:2}});
  assert.equal(pending,first);
  pending();
  assert.deepEqual(picks,[2]);
  assert.deepEqual(focused,['poi']);
  move({endPosition:{x:3}});
  hide();
  assert.equal(cancelled,1);
  assert.equal(pending,null);
  assert.deepEqual(picks,[2]);
});
