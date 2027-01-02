/* Presentation only: immutable destination snapshot, local SDK, no hosted layers. */
'use strict';
(async function () {
  window.ORCViewerStage = 'config-request';
  window.ORCViewerReady = false;
  window.ORCViewerError = null;
  window.ORCManualCameraRevision = 0;
  const status = document.getElementById('status');
  let viewer;
  let snapshot;
  let tiledMap;
  let imageryStack;
  let imageryPyramids;
  let boundaryOverlay;
  let roadOverlay;
  let mapLayers;
  let poiOverlay;
  let routeOverlay;
  let terrainHillshade;
  let closing = false;
  const close = document.getElementById('close');
  document.querySelectorAll('nav button').forEach(button => { button.disabled = true; });
  close.disabled = true;
  try {
    const response = await fetch('/config.json');
    if (!response.ok) throw new Error('Unable to load the destination');
    snapshot = await response.json();
    document.body.classList.toggle('embedded', Boolean(snapshot.embedded));
    if (snapshot.embedded) {
      const controls = document.getElementById('map-controls');
      const toggle = document.getElementById('controls-toggle');
      controls.hidden = true;
      toggle.hidden = false;
      toggle.onclick = () => {
        controls.hidden = !controls.hidden;
        toggle.setAttribute('aria-expanded',String(!controls.hidden));
      };
      // Keep long data diagnostics accessible without covering the embedded map.
      document.getElementById('status').title = 'Local offline map';
    }
    close.disabled = false;
    close.onclick = async () => {
      if (closing) return;
      closing = true;
      close.disabled = true;
      try {
        const result = await fetch('/close', {method:'POST', headers:{'X-ORC-Token':snapshot.close_token}});
        if (!result.ok) throw new Error('Close request failed');
        status.textContent = 'Returning to ORC…';
      } catch (error) {
        status.textContent = error.message + '; use the window close button';
        closing = false;
        close.disabled = false;
      }
    };
    const C = window.Cesium;
    if (!C) throw new Error('Local Cesium SDK did not load');
    C.Ion.defaultAccessToken = '';
    window.ORCViewerStage = 'cesium-viewer-construction';
    viewer = new C.Viewer('map', {
      baseLayer:false, terrainProvider:new C.EllipsoidTerrainProvider(),
      geocoder:false, baseLayerPicker:false, animation:false, timeline:false,
      homeButton:false, navigationHelpButton:false, fullscreenButton:false,
      sceneModePicker:false, infoBox:false, selectionIndicator:false,
      requestRenderMode:true, maximumRenderTimeChange:Infinity,
      contextOptions:{webgl:{powerPreference:'high-performance'}}
    });
    let flightActive = false;
    // Measure rendered frames only; idle request-render gaps are not GPU load.
    let previousFrameTime = null;
    let frameIntervalMs = null;
    let frameCount = 0;
    let activeSamples = 0;
    let slowSamples = 0;
    let fastSamples = 0;
    let lastScaleChange = -Infinity;
    viewer.targetFrameRate = 60;
    viewer.scene.postRender.addEventListener(() => {
      const now = performance.now();
      frameCount++;
      const interval = previousFrameTime === null ? null : now - previousFrameTime;
      previousFrameTime = now;
      if (interval === null || interval > 250 || interval <= 0) {
        frameIntervalMs = null;
        activeSamples = slowSamples = fastSamples = 0;
        return;
      }
      frameIntervalMs = frameIntervalMs === null ? interval : frameIntervalMs * .9 + interval * .1;
      activeSamples++;
      // Only adapt during sustained virtual flight, not sparse map/telemetry updates.
      if (!flightActive) {
        slowSamples = fastSamples = 0;
        return;
      }
      slowSamples = frameIntervalMs > 40 ? slowSamples + 1 : 0;
      fastSamples = frameIntervalMs < 22 ? fastSamples + 1 : 0;
      if (now - lastScaleChange < 5000) return;
      const scale = viewer.resolutionScale;
      const next = slowSamples >= 90 ? Math.max(.75, scale - .125)
        : fastSamples >= 240 ? Math.min(1, scale + .125) : scale;
      if (next !== scale) {
        viewer.resolutionScale = next;
        lastScaleChange = now;
        slowSamples = fastSamples = 0;
        viewer.scene.requestRender();
      }
    });
    window.ORCRenderDiagnostics = () => ({
      rendered_frames:frameCount, active_samples:activeSamples,
      frame_interval_ms:frameIntervalMs, resolution_scale:viewer.resolutionScale,
      target_frame_rate:viewer.targetFrameRate
    });
    window.ORCViewerStage = 'local-layers';
    window.ORCViewerStage = 'reference-globe';
    await window.ORCReferenceGlobeLayer(viewer,C);
    if (closing || viewer.isDestroyed()) return;
    const terrain = snapshot.terrain ? window.ORCLocalTerrain(snapshot.terrain,C,
      [snapshot.longitude_rad,snapshot.latitude_rad]) : null;
    window.ORCViewerStage = 'terrain-data';
    // Start the globe and controls while the nearby elevation mesh loads.
    // A detailed mesh is not a prerequisite for the first interactive frame.
    const terrainReady = terrain ? terrain.ready.then(() => true, error => {
      status.hidden = false;
      status.textContent = 'Terrain detail unavailable: '+error.message;
      return false;
    }) : Promise.resolve(false);
    if (terrain) {
      terrain.setScale(viewer, snapshot.terrain_scale);
      terrain.setVisible(viewer, snapshot.terrain_visible);
    }
    viewer.scene.globe.baseColor = C.Color.fromCssColorString('#174963');
    boundaryOverlay=window.ORCBoundaryOverlay(viewer,snapshot.boundary_overlay,C);
    const groundHeight = terrain ? terrain.heightAt(snapshot.longitude_rad,snapshot.latitude_rad) : 0;
    let target = C.Cartesian3.fromRadians(snapshot.longitude_rad, snapshot.latitude_rad,groundHeight+3);
    document.getElementById('destination').textContent = snapshot.label;
    const destinationMarker = viewer.entities.add({position:target, show:snapshot.destination_marker_visible !== false,
      // The selected POI is an overlay at its real location: building geometry
      // must not hide the destination while the camera remains tilted.
      point:{pixelSize:14,color:C.Color.CYAN,outlineColor:C.Color.WHITE,outlineWidth:2,
        disableDepthTestDistance:Number.POSITIVE_INFINITY},
      label:{text:snapshot.label,font:'bold 16px sans-serif',pixelOffset:new C.Cartesian2(0,-26),
        fillColor:C.Color.WHITE,showBackground:true,backgroundColor:C.Color.BLACK.withAlpha(.8),
        backgroundPadding:new C.Cartesian2(7,5),disableDepthTestDistance:Number.POSITIVE_INFINITY}});
    const buildings = snapshot.buildings
      ? window.ORCLocalBuildings(viewer, snapshot.buildings, C, terrain?.heightAt)
      : null;
    if (buildings) buildings.source.show = snapshot.buildings_visible;
    tiledMap = snapshot.map_tiles ? window.ORCLocalMapTiles(viewer, snapshot.map_tiles, C,
      terrain?.heightAt, snapshot.buildings_visible) : null;
    const buildingLabel = tiledMap ? "Tiled buildings: tagged heights; floor estimates appear close in; placeholders hidden"
      : buildings ? buildings.label : "buildings not installed";
    function bindVisibility(id, source) {
      const button = document.getElementById(id);
      button.disabled = !source;
      button.setAttribute('aria-pressed', String(Boolean(source?.show)));
      if (!source) button.title = 'Building pack not installed';
      button.onclick = () => {
        source.show = !source.show;
        button.setAttribute('aria-pressed', String(source.show));
        viewer.scene.requestRender();
      };
    }
    const cameraReadout = document.getElementById('camera');
    let previousReadout = null;
    viewer.scene.postRender.addEventListener(() => {
      const height = Math.round(viewer.camera.positionCartographic.height);
      const tilt = Math.round(C.Math.toDegrees(viewer.camera.pitch)+90);
      const heading = Math.round(C.Math.toDegrees(viewer.camera.heading))%360;
      const key = snapshot.embedded ? String(tilt) : `${height}:${tilt}:${heading}`;
      if (key === previousReadout) return;
      previousReadout = key;
      const text = snapshot.embedded ? `Tilt ${tilt}°` : `Scene height ${height.toLocaleString()} m · tilt ${tilt}° · heading ${heading}°`;
      cameraReadout.textContent = text;
    });
    const cameraControls = window.ORCCameraControls(viewer, snapshot, C, terrain?.heightAt);
    for (const event of ['pointerdown','wheel']) {
      viewer.scene.canvas.addEventListener(event, () => { window.ORCManualCameraRevision++; }, {passive:true});
    }
    window.ORCUpdateVehicle = window.ORCVehicleFollow(viewer, snapshot, C, terrain?.heightAt);
    const aircraft = viewer.entities.add({id:'orc-virtual-flight',show:false,
      point:{pixelSize:13,color:C.Color.CYAN,outlineColor:C.Color.BLACK,outlineWidth:2},
      label:{text:'Virtual aircraft',font:'13px sans-serif',pixelOffset:new C.Cartesian2(0,-20)}});
    const traffic = new Map();
    let selectedAircraft = null;
    window.ORCConsumeAircraftSelection = () => {
      const selection = selectedAircraft;
      selectedAircraft = null;
      return selection;
    };
    const trafficState = new Map();
    window.ORCUpdateTraffic = snapshot => {
      const retained = new Set();
      let changed = false;
      for (const report of snapshot) {
        if (![report.longitude_rad,report.latitude_rad].every(Number.isFinite)) continue;
        retained.add(report.id);
        let marker = traffic.get(report.id);
        if (!marker) {
          marker = viewer.entities.add({id:'adsb:'+report.id,
            point:{pixelSize:8,color:C.Color.ORANGE,outlineColor:C.Color.BLACK,outlineWidth:1},
            label:{font:'12px sans-serif',pixelOffset:new C.Cartesian2(0,-16)}});
          traffic.set(report.id,marker);
        }
        const altitude = Number.isFinite(report.altitude_m) ? report.altitude_m
          : (terrain?.heightAt(report.longitude_rad,report.latitude_rad) || 0)+8;
        const previous = trafficState.get(report.id);
        if (!previous || previous.longitude !== report.longitude_rad ||
            previous.latitude !== report.latitude_rad || previous.altitude !== altitude) {
          marker.position = C.Cartesian3.fromRadians(report.longitude_rad,report.latitude_rad,altitude);
          changed = true;
        }
        if (!previous || previous.label !== report.label) {
          marker.label.text = report.label;
          changed = true;
        }
        if (changed && (!previous || previous.longitude !== report.longitude_rad ||
            previous.latitude !== report.latitude_rad || previous.altitude !== altitude ||
            previous.label !== report.label)) {
          trafficState.set(report.id,{longitude:report.longitude_rad,
            latitude:report.latitude_rad,altitude,label:report.label});
        }
      }
      for (const [id,marker] of traffic) {
        if (retained.has(id)) continue;
        viewer.entities.remove(marker);
        traffic.delete(id);
        trafficState.delete(id);
        changed = true;
      }
      if (changed) viewer.scene.requestRender();
      return true;
    };
    function setCameraPose(pose) {
      viewer.camera.setView({
        destination:C.Cartesian3.fromRadians(pose.longitude_rad, pose.latitude_rad, pose.altitude_m),
        orientation:{heading:pose.heading_rad, pitch:pose.pitch_rad, roll:pose.roll_rad}
      });
    }
    const flightKeys = {ArrowLeft:'left',ArrowRight:'right',ArrowUp:'climb',ArrowDown:'descend',
      ' ':'pause',c:'camera',r:'reset',x:'straight','+':'faster','-':'slower',Escape:'stop'};
    const flightActions = [];
    window.ORCConsumeFlightActions = () => flightActions.splice(0);
    window.addEventListener('keydown', event => {
      const action = flightKeys[event.key];
      if (!flightActive || !action || typeof action !== 'string') return;
      event.preventDefault();
      event.stopImmediatePropagation();
      if (!event.repeat && flightActions.length < 16) flightActions.push(action);
    }, true);
    window.ORCUpdateFlight = frame => {
      if (!frame && !flightActive) return true;
      flightActive = Boolean(frame);
      if (!frame) {
        flightActions.length = 0;
        viewer.resolutionScale = 1;
        slowSamples = fastSamples = 0;
      }
      aircraft.show = Boolean(frame && frame.view !== 'cockpit');
      if (frame) {
        const position = C.Cartesian3.fromRadians(frame.longitude_rad, frame.latitude_rad, frame.altitude_m);
        aircraft.position = position;
        if (frame.camera) setCameraPose(frame.camera);
      }
      viewer.scene.requestRender();
      return true;
    };
    const aircraftCamera = window.ORCAircraftCamera(viewer, C, () => flightActive);
    window.ORCUpdateAircraftCamera = aircraftCamera.update;
    window.ORCConsumeAircraftCameraCancel = aircraftCamera.consumeCancel;
    poiOverlay=window.ORCPoiOverlay(viewer,C,terrain?.heightAt);
    window.ORCUpdatePois=state=>poiOverlay.update(state);
    window.ORCConsumePoiSelection=()=>poiOverlay.consumeSelection();
    viewer.screenSpaceEventHandler.setInputAction(movement=>{
      const picked=viewer.scene.pick(movement.position);
      const id = picked?.id?.id;
      if (typeof id === 'string' && id.startsWith('adsb:') && traffic.has(id.slice(5))) {
        selectedAircraft = id.slice(5);
      } else {
        poiOverlay.select(id);
      }
    },C.ScreenSpaceEventType.LEFT_CLICK);
    let hoverFrame = null;
    let hoverPosition = null;
    viewer.screenSpaceEventHandler.setInputAction(movement=>{
      hoverPosition = C.Cartesian2.clone(movement.endPosition, hoverPosition || undefined);
      if (hoverFrame !== null) return;
      hoverFrame = window.requestAnimationFrame(() => {
        hoverFrame = null;
        if (closing || viewer.isDestroyed() || !hoverPosition) return;
        const picked=viewer.scene.pick(hoverPosition);
        poiOverlay.focus(picked?.id?.id);
      });
    },C.ScreenSpaceEventType.MOUSE_MOVE);
    window.addEventListener('pagehide', () => {
      if (hoverFrame !== null) window.cancelAnimationFrame(hoverFrame);
      hoverFrame = null;
      hoverPosition = null;
    });
    routeOverlay=window.ORCRouteOverlay(viewer,C,terrain?.heightAt);
    window.ORCUpdateRoute=state=>routeOverlay.update(state);
    document.getElementById('pitch-up').onclick = () => { cameraControls.pitch(1); tilted=true; };
    document.getElementById('pitch-down').onclick = () => { cameraControls.pitch(-1); tilted=true; };
    for (const [id,right,up] of [['pan-up',0,1],['pan-down',0,-1],['pan-left',-1,0],['pan-right',1,0]]) {
      document.getElementById(id).onclick = () => cameraControls.pan(right,up);
    }
    let tilted = true;
    function reset() {
      viewer.camera.lookAt(target, new C.HeadingPitchRange(0,
        tilted ? snapshot.tilt_rad-Math.PI/2 : -Math.PI/2, snapshot.distance_m));
      viewer.camera.lookAtTransform(C.Matrix4.IDENTITY);
      viewer.scene.requestRender();
    }
    document.getElementById('reset').onclick = () => {
      window.ORCManualCameraRevision++;
      tilted=true;
      if (terrain) {terrainScale=1; updateTerrain();}
      reset();
    };
    document.getElementById('tilt').onclick = () => { tilted=!tilted; reset(); };
    document.getElementById('north').onclick = () => {
      viewer.camera.setView({orientation:{heading:0,pitch:viewer.camera.pitch,roll:0}});
      viewer.scene.requestRender();
    };
    document.getElementById('zoom-in').onclick = () => {
      viewer.camera.zoomIn(Math.max(50,viewer.camera.positionCartographic.height*.25));
      viewer.scene.requestRender();
    };
    document.getElementById('zoom-out').onclick = () => {
      viewer.camera.zoomOut(Math.max(50,viewer.camera.positionCartographic.height*.25));
      viewer.scene.requestRender();
    };
    window.ORCExplorationCamera = action => {
      if (action === 'recenter' || action === 'reset') { reset(); return true; }
      if (action === 'dimension') {
        const tilt = viewer.camera.pitch+Math.PI/2;
        tilted = tilt < .001;
        cameraControls.pitch(0, tilted ? snapshot.tilt_rad : 0);
        return true;
      }
      const allowed = ['pan-up','pan-down','pan-left','pan-right','zoom-in','zoom-out','pitch-up','pitch-down','north'];
      if (!allowed.includes(action)) return false;
      document.getElementById(action).onclick();
      return true;
    };
    document.getElementById('tilt').onclick = () => window.ORCExplorationCamera('dimension');
    viewer.scene.renderError.addEventListener((_scene,error) => {
      window.ORCViewerError = error.message;
      window.ORCViewerReady = false;
      status.hidden = false;
      status.textContent = 'Rendering stopped: '+error.message+' — return and retry';
    });
    document.querySelectorAll('nav button').forEach(button => { button.disabled = false; });
    const roadsButton=document.getElementById('roads');
    const placesButton=document.getElementById('places');
    roadsButton.disabled=!snapshot.roads_available;
    placesButton.disabled=!snapshot.roads_available;
    roadsButton.title=snapshot.roads_available?'Major roads and freeway references':'Install offline vector map data to enable roads';
    placesButton.title=snapshot.roads_available?'Selected city and community names':'Install offline vector map data to enable place names';
    if(snapshot.roads_available) {
      roadOverlay=window.ORCRoadOverlay(viewer,C,terrain?.heightAt,error=>{
        status.hidden=false;status.textContent='Road overlay unavailable: '+error.message;
      },snapshot.roads_max_zoom);
      roadsButton.onclick=()=>{roadOverlay.roadsVisible=!roadOverlay.roadsVisible;roadsButton.setAttribute('aria-pressed',String(roadOverlay.roadsVisible));};
      placesButton.onclick=()=>{roadOverlay.placesVisible=!roadOverlay.placesVisible;placesButton.setAttribute('aria-pressed',String(roadOverlay.placesVisible));};
    }

    const terrainButton = document.getElementById('terrain');
    terrainButton.disabled = !terrain;
    let terrainVisible = snapshot.terrain_visible;
    let terrainScale = snapshot.terrain_scale;
    const scaleButton = document.getElementById('terrain-scale');
    scaleButton.disabled = !terrain || !terrainVisible;
    const cuesButton = document.getElementById('terrain-cues');
    const terrainCues = terrain ? window.ORCTerrainCues(viewer,C) : null;
    terrainHillshade = terrain ? window.ORCTerrainHillshade(viewer,snapshot.terrain,C,error=>{
      status.hidden=false;status.textContent='Terrain hillshade unavailable: '+error.message;
    },terrain.loadTile) : null;
    let cuesVisible = Boolean(snapshot.terrain_shading_visible);
    cuesButton.disabled = !terrain || !terrainVisible;
    function updateTerrain() {
      terrain.setScale(viewer, terrainScale);
      terrain.setVisible(viewer, terrainVisible);
      scaleButton.disabled = !terrainVisible;
      cuesButton.disabled = !terrainVisible;
      scaleButton.textContent = `Height ${terrainScale}×`;
      scaleButton.title = terrainScale === 1 ? 'Actual elevations' : 'Exaggerated terrain; source elevations unchanged';
      target = C.Cartesian3.fromRadians(snapshot.longitude_rad, snapshot.latitude_rad,
        terrain.heightAt(snapshot.longitude_rad,snapshot.latitude_rad)+3);
      destinationMarker.position = target;
      buildings?.refreshGround();
      tiledMap?.refreshGround();
      roadOverlay?.refreshGround();
      terrainCues?.setScale(terrainScale);
      terrainCues?.setEnabled(terrainVisible && cuesVisible);
      terrainHillshade?.setEnabled(terrainVisible && cuesVisible);
      cuesButton.setAttribute('aria-pressed', String(terrainVisible && cuesVisible));
      terrainButton.setAttribute('aria-pressed', String(terrainVisible));
      terrainButton.textContent = terrainVisible ? 'Ground: Relief' : 'Ground: Flat';
      document.getElementById('terrain-status').textContent = terrainVisible
        ? `Relief ground · sampled range ${terrain.sourceReliefM.toFixed(0)} m · ${terrainScale}×${terrainScale>1 ? ' exaggerated' : ' actual'}${cuesVisible ? ' · contrast hillshade · 10 m contours' : ''}`
        : 'Flat ground comparison';
      if (snapshot.embedded) {
        const readout = document.getElementById('terrain-status');
        readout.title = readout.textContent;
        readout.textContent = terrainVisible ? `${terrainScale}× relief${terrainScale>1 ? ' · exaggerated' : ''}` : 'Flat ground';
      }
      viewer.scene.requestRender();
    }
    if (terrain) {
      terrainButton.onclick = () => { terrainVisible = !terrainVisible; updateTerrain(); };
      scaleButton.onclick = () => {terrainScale=terrainScale%4+1; updateTerrain();};
      cuesButton.onclick = () => {cuesVisible=!cuesVisible;updateTerrain();};
      updateTerrain();
      terrainReady.then(ready => {
        if (ready && !closing && !viewer.isDestroyed()) updateTerrain();
      });
    }
    bindVisibility('buildings', tiledMap || buildings?.source);
    reset();
    const imageCoverage = snapshot.imagery_layers?.[0] || snapshot.imagery || (snapshot.map_tiles?.tiles.some(t=>t.imagery_url) ? snapshot.map_tiles.coverage : null);
    const insideImagery = imageCoverage && snapshot.longitude_rad >= imageCoverage.west_rad
      && snapshot.longitude_rad <= imageCoverage.east_rad && snapshot.latitude_rad >= imageCoverage.south_rad
      && snapshot.latitude_rad <= imageCoverage.north_rad;
    const tileCoverage = snapshot.map_tiles?.coverage;
    const outsideTiles = tileCoverage && (snapshot.longitude_rad < tileCoverage.west_rad
      || snapshot.longitude_rad > tileCoverage.east_rad || snapshot.latitude_rad < tileCoverage.south_rad
      || snapshot.latitude_rad > tileCoverage.north_rad);
    const coverageLabel = outsideTiles ? 'Selected place outside installed 3D coverage · '
      : imageCoverage && !insideImagery ? 'Selected place outside installed imagery coverage · ' : '';
    const terrainTiles = snapshot.terrain?.tiles || (snapshot.terrain ? [snapshot.terrain] : []);
    const terrainLabel = terrain ? snapshot.terrain?.page_url ? 'relative relief (nearby grids loaded on demand)' : `relative relief (${terrainTiles.length} grid${terrainTiles.length===1?'':'s'})` : 'terrain not installed';
    status.textContent = `Offline reference globe · imagery not installed · ${terrainLabel} · ${buildingLabel}`;
    if (tiledMap) {
      status.textContent = `Offline · ${coverageLabel}${snapshot.map_tiles.coverage.title} · ${terrainLabel} · ${buildingLabel}`;
      tiledMap.update();
    }
    imageryPyramids = window.ORCImageryPyramids(viewer,snapshot.imagery_pyramids || [],C);
    if(snapshot.imagery_pyramids?.length) status.textContent = `Offline · Detail imagery installed · ${terrainLabel} · ${buildingLabel}`;

    // Optional imagery must not hold the first interactive globe frame hostage.
    async function loadImagery() {
      if (snapshot.imagery_layers?.length) {
        imageryStack = await window.ORCLocalImageryLayers(viewer,snapshot.imagery_layers,C,(error,layer)=>{
          status.hidden=false;
          status.textContent='Imagery layer unavailable: '+layer.title+' · '+error.message;
        });
        if (closing || viewer.isDestroyed()) return;
        if (!/unavailable/i.test(status.textContent)) status.textContent = `Offline · ${snapshot.imagery_layers[0].title} + ${snapshot.imagery_layers.length-1} detail packs · ${terrainLabel} · ${buildingLabel}`;
      } else if (snapshot.imagery) {
        const layer = snapshot.imagery;
        try {
          const provider = await C.SingleTileImageryProvider.fromUrl(layer.url, {
            rectangle:C.Rectangle.fromRadians(layer.west_rad,layer.south_rad,layer.east_rad,layer.north_rad),
            credit:layer.attribution
          });
          if (closing || viewer.isDestroyed()) return;
          // A real opaque image layer prevents bounded-image stretching and gives
          // transparent no-data pixels a reliable blue surface to composite onto.
          await window.ORCReferenceGlobeLayer(viewer,C);
          if (closing || viewer.isDestroyed()) return;
          viewer.imageryLayers.addImageryProvider(provider);
          viewer.scene.requestRender();
          status.textContent = `Offline · ${coverageLabel}${layer.title} · ${terrainLabel} · ${buildingLabel}`;
        } catch (error) {
          if (!closing) status.textContent = 'Imagery unavailable: '+error.message+' · reference globe remains usable';
        }
      }
    }
    loadImagery().catch(error => {
      if (!closing && !viewer.isDestroyed()) {
        status.hidden = false;
        status.textContent = 'Imagery unavailable: '+error.message+' · reference globe remains usable';
      }
    });
    window.ORCViewerStage = 'map-controls';
    mapLayers=window.ORCMapLayers(viewer,snapshot,document);
    window.ORCMapLayerState=()=>mapLayers.state();
    window.ORCMapLayerAction=action=>mapLayers.request(action);
  } catch (error) {
    window.ORCViewerError = error.message;
    status.textContent = 'Unable to render: '+error.message+' — use Return to ORC or the window close button';
  }
  if (viewer && !window.ORCViewerError) {
    window.ORCViewerStage = 'waiting-first-frame';
    // A rendered frame makes the view usable while terrain/imagery stream in.
    // globe.tilesLoaded waits for every visible tile and is not a startup gate.
    const remove = viewer.scene.postRender.addEventListener(() => {
      remove();
      setTimeout(() => {
        if (!viewer.isDestroyed() && !window.ORCViewerError) {
          window.ORCViewerStage = 'first-frame-ready';
          window.ORCViewerReady = true;
        }
      }, 750);
    });
    viewer.scene.requestRender();
  }
  if (snapshot?.embedded) {
    const statusText = document.getElementById('status');
    document.getElementById('controls-toggle').title = statusText.textContent;
    // Rendering errors stay visible. Normal dataset diagnostics belong in a tooltip.
    if (!/unavailable|Unable|stopped/i.test(statusText.textContent)) statusText.hidden = true;
    document.getElementById('tiles-status').hidden = true;
  }
  window.addEventListener('pagehide', () => { mapLayers?.destroy(); roadOverlay?.destroy(); terrainHillshade?.destroy(); boundaryOverlay?.destroy(); imageryPyramids?.destroy(); imageryStack?.destroy(); tiledMap?.destroy(); if (viewer && !viewer.isDestroyed()) viewer.destroy(); });
})();
