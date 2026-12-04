ObjC.import('AppKit');
function run(argv){ const ws=$.NSWorkspace.sharedWorkspace; const img=ws.iconForFile(argv[0]); img.setSize($.NSMakeSize(256,256));
 const rep=$.NSBitmapImageRep.imageRepWithData(img.TIFFRepresentation); const png=rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG,$());
 png.writeToFileAtomically(argv[1],true); return 'ok'; }
