library(expirest)
library(arrow)
base <- Sys.getenv("AUDIT_REFERENCE_DIR", unset="reference")
dir.create(base,recursive=TRUE,showWarnings=FALSE)
data(exp1);data(exp2);data(exp4)
sets <- list(cics=exp1[exp1$Batch %in% c("b2","b5","b7"),],dics=exp1[exp1$Batch %in% c("b3","b4","b5"),],dids=exp1[exp1$Batch %in% c("b4","b5","b8"),],exp2=exp2,exp4=exp4)
comb <- combn(levels(exp1$Batch),3,simplify=FALSE)
for (b in comb) sets[[paste(b,collapse="_")]] <- exp1[exp1$Batch %in% b,]
rows <- list(); curves <- list(); coefficients <- list()
for (nm in names(sets)) {
 d <- droplevels(sets[[nm]])
 response <- if (nm=="exp2") "Related" else if(nm=="exp4") "Conc" else "Potency"
 sl <- if(nm=="exp2") 0.5 else 95
 side <- if(nm=="exp2") "upper" else "lower"
 r <- suppressWarnings(expirest_osle(d,response_vbl=response,time_vbl="Month",batch_vbl="Batch",sl=sl,sl_sf=if(nm=="exp2")1 else 3,srch_range=c(0,60),sf_option="tight",ivl="confidence",ivl_type="one.sided",ivl_side=side,tol=1e-10))
 model <- r$Model.Type$type.acronym
 chosen <- if(model=="dids") "dids.pmse" else model
 fs <- anova(r$Models$dics,r$Models$dids.pmse)
 fi <- anova(r$Models$cics,r$Models$dics)
 rows[[nm]] <- data.frame(case=nm,model=model,spec=sl,direction=side,n=nrow(d),batches=nlevels(d$Batch),p_slope=fs$`Pr(>F)`[2],p_intercept=fi$`Pr(>F)`[2],root_aligned=unname(r$POI[chosen]),root_individual_MSE=unname(r$POI["dids"]))
 export <- data.frame(batch=as.character(d$Batch),time=d$Month,value=d[[response]])
 write_parquet(export,file.path(base,paste0(nm,".parquet")))
 mdl <- r$Models[[chosen]]
 nd <- expand.grid(Batch=levels(d$Batch),Month=c(0,12,24))
 nd$Batch <- factor(nd$Batch,levels=levels(d$Batch))
 pred <- predict(mdl,newdata=nd,interval="confidence",level=.90)
 curves[[nm]] <- data.frame(case=nm,batch=as.character(nd$Batch),time=nd$Month,mean=pred[,"fit"],lower=pred[,"lwr"],upper=pred[,"upr"])
 coefficients[[nm]] <- data.frame(case=nm,term=names(coef(mdl)),estimate=as.numeric(coef(mdl)))
}
write_parquet(do.call(rbind,rows),file.path(base,"all_reference_results.parquet"))
write_parquet(do.call(rbind,curves),file.path(base,"all_reference_curves.parquet"))
write_parquet(do.call(rbind,coefficients),file.path(base,"all_reference_coefficients.parquet"))
print(do.call(rbind,rows)[1:5,])
cat("Reference cases completed:",length(rows),"\n")