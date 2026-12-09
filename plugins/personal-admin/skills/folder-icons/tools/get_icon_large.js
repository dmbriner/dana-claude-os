// usage: osascript -l JavaScript get_icon_large.js <folder> <out.png>
ObjC.import('AppKit');
function run(argv){ const img=$.NSWorkspace.sharedWorkspace.iconForFile(argv[0]);
 const W=2048; const rep=$.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(null,W,W,8,4,true,false,$.NSDeviceRGBColorSpace,0,0);
 $.NSGraphicsContext.saveGraphicsState; $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
 img.drawInRectFromRectOperationFraction($.NSMakeRect(0,0,W,W),$.NSZeroRect,$.NSCompositingOperationSourceOver,1.0);
 $.NSGraphicsContext.restoreGraphicsState;
 rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG,$()).writeToFileAtomically(argv[1],true); return 'ok'; }
