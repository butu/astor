#engine v8
// ----------------------------------------------------------------------------
// b2stacker – launch script for PixInsight/WBPP (route B of the concept).
//
// Call (no paths on the command line except the job):
//   PixInsight.exe -n --automation-mode -r="<this script>,job=<job.json>" --force-exit
//
// The job (JSON, written by b2stacker) contains:
//   outputDirectory  output folder (in <workdir>/temp)
//   result           result file that this script writes
//   status           status file for the event script (progress)
//   eventScript      path to the event script (optional)
//   sessionKeyword   name of the grouping keyword that links the lights and flats of one night
//   params           WBPP settings as { engineProperty: value }
//   indexed          WBPP settings per frame type (bias, dark, flat, light), e.g. { "rejection": [null, null, null, 3] };
//                    rejection as a number as in the WBPP help: 0 Percentile, 1 Winsorized, 2 Linear Fit, 3 ESD, 4 RCR, 5 Auto
//   files            [{ path, type: bias|dark|flat|light, session? }]
//   drizzle          optional { enabled, scale, dropShrink, function } for all light groups after calibration
//   dryRun           true = only build and report the groups, do not compute
//
// Important: PixInsight 1.9.6 does not run scripts without "#engine v8" in the first line.
// Real paths, no links/copies; commas in paths are no problem here.
// ----------------------------------------------------------------------------
// b2stacker fills in the path when writing the script (WBPP of the PixInsight installation in use):
#include "__WBPP_MAIN__"

function b2Arg( name )
{
   for ( let i = 0; i < Runtime.jsArguments.length; ++i )
   {
      let a = Runtime.jsArguments[ i ];
      if ( a.indexOf( name + "=" ) == 0 )
         return a.substring( name.length + 1 );
   }
   return undefined;
}

function b2Norm( p )
{
   return String( p ).replace( /\\/g, "/" ).toLowerCase();
}

function b2Run()
{
   let jobPath = b2Arg( "job" );
   let job = JSON.parse( File.readTextFile( jobPath ) );
   let out = { job: jobPath, started: ( new Date ).toISOString(), ok: false, phase: "start", added: 0, notAdded: [],
               groups: [], pixinsight: "", wbpp: "" };
   let save = () =>
   {
      try { File.writeTextFile( job.result, JSON.stringify( out, null, 1 ) ); } catch ( x ) {}
   };
   try
   {
      out.pixinsight = [ CoreApplication.versionMajor, CoreApplication.versionMinor, CoreApplication.versionRelease,
                         CoreApplication.versionRevision ].join( "." ) + " build " + CoreApplication.versionBuild;
      out.wbpp = BPP.Version.WBPP_VERSION;
      save();

      engine.id = BPP.Version.WBPP_ID;
      engine.title = BPP.Version.WBPP_TITLE;
      engine.version = BPP.Version.WBPP_VERSION;
      engine.fastMode = false;
      engine.loadSettingsKeyBase = BPP.Version.WBPP_SETTINGS_KEY_BASE;
      engine.saveSettingsKeyBase = BPP.Version.WBPP_SETTINGS_KEY_BASE;
      engine.automationMode = true;
      engine.preRunMessages = [];
      engine.groupsManager.clear();
      engine.parametersManager.setDefaultParameters();

      out.phase = "params";
      // Start check: every setting must exist in this WBPP version, with the same type
      // (number/yes-no/text) as the default. Otherwise WBPP only fails in the middle of the run (e.g.
      // StarAlignment.hotPixelFilterRadius(): numeric value expected) – here it shows up after seconds.
      out.paramErrors = [];
      out.paramTypes = {};
      for ( let k in job.params || {} )
      {
         let v = job.params[ k ], d = engine[ k ];
         out.paramTypes[ k ] = d === undefined ? "undefined" : d === null ? "null" : typeof d;
         if ( d === undefined )
            out.paramErrors.push( k + ": does not exist in WBPP " + BPP.Version.WBPP_VERSION );
         else if ( d !== null && typeof d != typeof v )
            out.paramErrors.push( k + ": WBPP expects " + typeof d + ", got " + typeof v + " (" + v + ")" );
      }
      if ( out.paramErrors.length > 0 )
      {
         out.error = "Settings do not fit WBPP – nothing computed: " + out.paramErrors.join( "; " );
         return;
      }
      for ( let k in job.params || {} )
         engine[ k ] = job.params[ k ];
      for ( let k in job.indexed || {} )
      {
         let arr = job.indexed[ k ];
         for ( let i = 0; i < arr.length; ++i )
            if ( arr[ i ] !== null && arr[ i ] !== undefined )
               // engine.rejection[] expects ImageIntegration constants, not the numbers 0–5 of the help
               engine[ k ][ i ] = ( k == "rejection" ) ? engine.rejectionFromIndex( arr[ i ] ) : arr[ i ];
      }
      out.rejection = engine.rejection.map( r => engine.rejectionName( r ) );
      engine.outputDirectory = job.outputDirectory;
      engine.platesolveFallbackManual = false;
      engine.frameSelectionInteractive = false;
      engine.localNormalizationInteractiveMode = false;
      if ( job.sessionKeyword )
      {
         engine.groupingKeywordsEnabled = true;
         engine.keywords.add( job.sessionKeyword, BPP.KeywordMode.PRE );
      }

      out.phase = "files";
      let types = { bias: ImageType.Bias, dark: ImageType.Dark, flat: ImageType.Flat, light: ImageType.Light };
      let session = {};
      for ( let f of job.files )
      {
         let r = engine.addFile( f.path, types[ f.type ] );
         if ( r && r.success === false )
            out.notAdded.push( { path: f.path, message: String( r.message ) } );
         else
            out.added++;
         if ( f.session )
            session[ b2Norm( f.path ) ] = f.session;
      }
      if ( job.sessionKeyword )
         engine.groupsManager.groupsForMode( BPP.GroupingMode.PRE ).forEach( g => g.fileItems.forEach( fi =>
         {
            let s = session[ b2Norm( fi.filePath ) ];
            if ( s )
               fi.fileKeywords[ job.sessionKeyword ] = s;
         } ) );
      engine.rebuild();
      if ( job.drizzle )
         engine.groupsManager.groupsForMode( BPP.GroupingMode.POST ).forEach( g =>
         {
            if ( g.imageType == ImageType.Light )
               g.setDrizzleData( job.drizzle );
         } );

      out.groups = engine.groupsManager.groups.map( g => ( {
         mode: g.mode == BPP.GroupingMode.POST ? "post" : "pre", type: String( g.imageType ), filter: g.filter,
         n: g.fileItems.length, keywords: g.keywords, drizzle: g.isDrizzleEnabled ? g.isDrizzleEnabled() : null,
         fastIntegration: g.fastIntegrationData ? !!g.fastIntegrationData.enabled : null } ) );
      save();
      if ( job.dryRun )
      {
         out.phase = "done";
         out.ok = true;
         return;
      }

      if ( job.eventScript )
      {
         engine.usePipelineScript = true;
         engine.pipelineScriptFile = job.eventScript;
      }
      out.phase = "run";
      save();
      CoreApplication.beginNonInteractive();
      engine.nonInteractiveExecution = true;
      try
      {
         engine.cleanProcessLog();
         engine.pipelineManager.initializeExecution();
         engine.pipelineManager.buildExecutionPipeline();
         engine.pipelineManager.runPipeline();
         engine.pipelineManager.postExecutionActions();
         out.interrupted = !!engine.operationQueue.interruptionRequested;
      }
      finally
      {
         engine.nonInteractiveExecution = false;
         CoreApplication.endNonInteractive();
         try { console.flush(); engine.consoleLogger.stopLogging(); } catch ( x ) {}
      }
      out.logFile = engine.logsFileName;
      out.phase = "done";
      out.ok = !out.interrupted;
   }
   catch ( x )
   {
      out.error = String( x.message ?? x );
      out.stack = String( x.stack ?? "" );
   }
   finally
   {
      out.finished = ( new Date ).toISOString();
      save();
   }
}

b2Run();
