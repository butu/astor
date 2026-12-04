// b2stacker – WBPP "pipeline builder script": CosmeticCorrection (auto detect) without darks and without a process icon.
//
// WBPP applies CosmeticCorrection only through a process icon; in automation mode (-n) there are no icons.
// This script is run by WBPP itself (parameters usePipelineBuilderScript / pipelineBuilderScriptFile,
// eval in the context of the WBPP engine: "this" = engine). It
//   1. returns a ready-configured CosmeticCorrection instance for the icon name "b2stacker_CC",
//   2. sets this name on all light groups (= WBPP's own "Cosmetic Correction" step after
//      calibration, with cache, log and file mapping as usual),
//   3. then builds WBPP's normal light pipeline.
// If something fails, WBPP builds the standard pipeline (without correction) – b2stacker detects that in the log.
{
   let B2_ICON = "b2stacker_CC";
   let B2_HOT = __HOT__;
   let B2_COLD = __COLD__;
   if ( !ProcessInstance.__b2_fromIcon )
   {
      ProcessInstance.__b2_fromIcon = ProcessInstance.fromIcon;
      ProcessInstance.fromIcon = function( id )
      {
         if ( id == B2_ICON )
         {
            let CC = new CosmeticCorrection;
            CC.useMasterDark = false;
            CC.useDefectList = false;
            CC.useAutoDetect = true;
            CC.hotAutoCheck = true;
            CC.hotAutoValue = B2_HOT;
            CC.coldAutoCheck = B2_COLD > 0;
            CC.coldAutoValue = B2_COLD > 0 ? B2_COLD : 3.0;
            CC.amount = 1.0;
            return CC;
         }
         return ProcessInstance.__b2_fromIcon( id );
      };
   }
   let b2Groups = this.groupsManager.groupsForMode( WBPPGroupingMode.PRE );
   let b2Count = 0;
   for ( let i = 0; i < b2Groups.length; ++i )
      if ( b2Groups[ i ].imageType == ImageType.LIGHT )
      {
         b2Groups[ i ].setCcTemplate( B2_ICON );
         b2Count++;
      }
   console.noteln( "b2stacker: CosmeticCorrection (Auto Detect, hot " + B2_HOT + " sigma) enabled for " + b2Count + " light group(s)" );
   this.buildPipelineForLight();
}
