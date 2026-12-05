// usage: osascript -l JavaScript logo_icon.js <logo.png|.svg> <hex> <out.png> <plain folder> [maxW=600] [maxH=250] [alpha]   (alpha: logo is white on transparent, use its alpha)
// Brand-color folder with the firm's real logo knocked out to white, trimmed, and fit to the same box.
ObjC.import('AppKit');
function hexc(h){return $.NSColor.colorWithSRGBRedGreenBlueAlpha(parseInt(h.substr(0,2),16)/255,parseInt(h.substr(2,2),16)/255,parseInt(h.substr(4,2),16)/255,1);}
function rgba(rep,x,y){const c=rep.colorAtXY(x,y).colorUsingColorSpace($.NSColorSpace.deviceRGBColorSpace);return [c.redComponent,c.greenComponent,c.blueComponent,c.alphaComponent];}
function raster(path){ // draw the logo (png/svg) into a bitmap ~700px wide
  const img=$.NSImage.alloc.initWithContentsOfFile(path); const s=img.size; const k=700/Math.max(s.width,s.height);
  const w=Math.round(s.width*k), h=Math.round(s.height*k);
  const rep=$.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(null,w,h,8,4,true,false,$.NSDeviceRGBColorSpace,0,0);
  $.NSGraphicsContext.saveGraphicsState; $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  img.drawInRectFromRectOperationFraction($.NSMakeRect(0,0,w,h),$.NSZeroRect,$.NSCompositingOperationSourceOver,1);
  $.NSGraphicsContext.restoreGraphicsState; return rep;
}
function run(a){
  const N=1024, maxW=+(a[4]||600), maxH=+(a[5]||250);
  const src=raster(a[0]), w=src.pixelsWide, h=src.pixelsHigh;
  const edge=[[1,1],[w-2,1],[1,h-2],[w-2,h-2],[Math.floor(w/2),1],[1,Math.floor(h/2)],[w-2,Math.floor(h/2)],[Math.floor(w/2),h-2]].map(p=>rgba(src,p[0],p[1]));
  const op=edge.filter(c=>c[3]>0.9); let bg;
  if(op.length>=5) bg=[0,1,2].map(i=>op.reduce((s,c)=>s+c[i],0)/op.length); else bg=[1,1,1]; // transparent logo: drop near-white
  const step=1, A=new Float32Array(w*h); let x0=w,y0=h,x1=0,y1=0;
  for(let y=0;y<h;y+=step)for(let x=0;x<w;x+=step){const c=rgba(src,x,y); const d=Math.abs(c[0]-bg[0])+Math.abs(c[1]-bg[1])+Math.abs(c[2]-bg[2]);
    const al=(a[6]=='alpha')?c[3]:Math.min(1,Math.max(0,(d-0.15)/0.3))*c[3]; A[y*w+x]=al; if(al>0.2){if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y;}}
  const tw=x1-x0+1, th=y1-y0+1;
  const m=$.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(null,tw,th,8,4,true,false,$.NSDeviceRGBColorSpace,0,0);
  for(let y=0;y<th;y++)for(let x=0;x<tw;x++)m.setColorAtXY($.NSColor.colorWithDeviceRedGreenBlueAlpha(1,1,1,A[(y+y0)*w+x+x0]*0.97),x,y);
  const mask=$.NSImage.alloc.initWithSize($.NSMakeSize(tw,th)); mask.addRepresentation(m);
  const k=Math.min(maxW/tw,maxH/th), dw=tw*k, dh=th*k;
  const R=$.NSMakeRect(0,0,N,N), folder=$.NSWorkspace.sharedWorkspace.iconForFile(a[3]); folder.setSize($.NSMakeSize(N,N));
  const out=$.NSImage.alloc.initWithSize($.NSMakeSize(N,N)); out.lockFocus;
  folder.drawInRectFromRectOperationFraction(R,$.NSZeroRect,$.NSCompositingOperationSourceOver,1);
  hexc(a[1]).set; $.NSRectFillUsingOperation(R,$.NSCompositingOperationSourceAtop);
  folder.drawInRectFromRectOperationFraction(R,$.NSZeroRect,$.NSCompositingOperationSoftLight,0.18);
  mask.drawInRectFromRectOperationFraction($.NSMakeRect((N-dw)/2,(N-dh)/2-40,dw,dh),$.NSZeroRect,$.NSCompositingOperationSourceOver,1);
  out.unlockFocus;
  $.NSBitmapImageRep.imageRepWithData(out.TIFFRepresentation).representationUsingTypeProperties($.NSBitmapImageFileTypePNG,$()).writeToFileAtomically(a[2],true);
  return 'ok '+tw+'x'+th;
}
