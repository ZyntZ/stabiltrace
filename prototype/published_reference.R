library(expirest)
library(arrow)
files <- list.files('data', pattern='^pavcnik2024_.*_(inverted|upright)\\.csv$', full.names=TRUE)
rows <- list()
for (file in files) {
 d <- read.csv(file, colClasses=c(record_id='character',batch='character'))
 d$batch <- factor(d$batch)
 sl <- if(grepl('pemetrexed',file)) 1.2 else if(grepl('sugammadex',file)) 0.8 else 1.5
 r <- suppressWarnings(expirest_osle(d,response_vbl='value',time_vbl='time_month',batch_vbl='batch',sl=sl,sl_sf=2,srch_range=c(0,60),sf_option='tight',ivl='confidence',ivl_type='one.sided',ivl_side='upper',tol=1e-10))
 model <- r$Model.Type$type.acronym;chosen <- if(model=='dids') 'dids.pmse' else model
 fs <- anova(r$Models$dics,r$Models$dids.pmse);fi <- anova(r$Models$cics,r$Models$dics)
 nm <- sub('\\.csv$','',basename(file))
 rows[[nm]] <- data.frame(case=nm, model=model, spec=sl, p_slope=fs$`Pr(>F)`[2],p_intercept=fi$`Pr(>F)`[2], root_aligned=unname(r$POI[chosen]),n=nrow(d))
}
write_parquet(do.call(rbind,rows),'reference/published_reference.parquet')
write.csv(do.call(rbind,rows),'outputs/published_reference_R.csv',row.names=FALSE)
print(do.call(rbind,rows))
