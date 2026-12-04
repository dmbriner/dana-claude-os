// usage: brand2.js <logo.png|none> <hex> <white|keep|text> <out.png> [label]
ObjC.import('AppKit');
function hexc(h){return $.NSColor.colorWithSRGBRedGreenBlueAlpha(parseInt(h.substr(0,2),16)/255,parseInt(h.substr(2,2),16)/255,parseInt(h.substr(4,2),16)/255,1);}
function rgb(c){c=c.colorUsingColorSpace($.NSColorSpace.deviceRGBColorSpace);return [c.redComponent,c.greenComponent,c.blueComponent,c.alphaComponent];}
function clean(logo){ // knock out the edge (background) color if the edges are opaque
  const src=$.NSBitmapImageRep.imageRepWithData(logo.TIFFRepresentation), w=src.pixelsWide, h=src.pixelsHigh;
  const e=[[1,1],[w-2,1],[1,h-2],[w-2,h-2],[Math.floor(w/2),1],[1,Math.floor(h/2)]].map(p=>rgb(src.colorAtXY(p[0],p[1])));
  const op=e.filter(c=>c[3]>0.9); if(op.length<4) return logo;
  const bg=[0,1,2].map(i=>op.reduce((s,c)=>s+c[i],0)/op.length);
  const dst=$.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(null,w,h,8,4,true,false,$.NSDeviceRGBColorSpace,0,0);
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){const c=rgb(src.colorAtXY(x,y)); const d=Math.abs(c[0]-bg[0])+Math.abs(c[1]-bg[1])+Math.abs(c[2]-bg[2]);
    dst.setColorAtXY($.NSColor.colorWithDeviceRedGreenBlueAlpha(c[0],c[1],c[2],Math.min(1,Math.max(0,(d-0.12)/0.3))*c[3]),x,y);}
  const im=$.NSImage.alloc.initWithSize($.NSMakeSize(w,h)); im.addRepresentation(dst); return im;
}
function run(a){
  const hex=a[1], mode=a[2], N=1024, op=$.NSCompositingOperationSourceOver, R=$.NSMakeRect(0,0,N,N);
  const folder=$.NSWorkspace.sharedWorkspace.iconForFile(a[5]||'/System'); folder.setSize($.NSMakeSize(N,N));
  const out=$.NSImage.alloc.initWithSize($.NSMakeSize(N,N)); out.lockFocus;
  folder.drawInRectFromRectOperationFraction(R,$.NSZeroRect,op,1);
  hexc(hex).set; $.NSRectFillUsingOperation(R,$.NSCompositingOperationSourceAtop);
  folder.drawInRectFromRectOperationFraction(R,$.NSZeroRect,$.NSCompositingOperationSoftLight,0.18);
  if(mode=='text'){
    const label=a[4], para=$.NSMutableParagraphStyle.alloc.init; para.alignment=$.NSTextAlignmentCenter;
    let size=(a[6]=='mono')?360:150; const font=()=>$.NSFont.fontWithNameSize('Didot',size)||$.NSFont.systemFontOfSize(size);
    let attrs=()=>$.NSDictionary.dictionaryWithObjectsForKeys($([font(),$.NSColor.whiteColor,para]),$([$.NSFontAttributeName,$.NSForegroundColorAttributeName,$.NSParagraphStyleAttributeName]));
    let str=$.NSString.alloc.initWithUTF8String(label);
    while(str.sizeWithAttributes(attrs()).width>(a[6]=='mono'?640:760) && size>40) size-=6;
    const sz=str.sizeWithAttributes(attrs()); str.drawAtPointWithAttributes($.NSMakePoint((N-sz.width)/2,(N-sz.height)/2-40),attrs());
  } else {
    const logo=clean($.NSImage.alloc.initWithContentsOfFile(a[0])); const s=mode=='white'?400:440, x=(N-s)/2, y=(N-s)/2-40;
    if(mode=='white'){const t=$.NSImage.alloc.initWithSize($.NSMakeSize(s,s)); t.lockFocus;
      logo.drawInRectFromRectOperationFraction($.NSMakeRect(0,0,s,s),$.NSZeroRect,op,1);
      $.NSColor.colorWithWhiteAlpha(1,0.96).set; $.NSRectFillUsingOperation($.NSMakeRect(0,0,s,s),$.NSCompositingOperationSourceAtop); t.unlockFocus;
      t.drawInRectFromRectOperationFraction($.NSMakeRect(x,y,s,s),$.NSZeroRect,op,1);}
    else logo.drawInRectFromRectOperationFraction($.NSMakeRect(x,y,s,s),$.NSZeroRect,op,1);
  }
  out.unlockFocus;
  $.NSBitmapImageRep.imageRepWithData(out.TIFFRepresentation).representationUsingTypeProperties($.NSBitmapImageFileTypePNG,$()).writeToFileAtomically(a[3],true);
  return 'ok';
}
