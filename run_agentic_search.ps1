param(
    [string]$TargetRoot = "D:/All_Programs/embed_code_demo/code",
    [string]$Config = "./config/config.yaml",
    [int]$Seed = 7,
    [string]$OutputDir = "./generated/reports/agentic_search",
    [string]$Extensions = ".c,.cc,.cpp,.cxx,.h,.hpp,.hxx,.inl,.s"
)

python requirement_consistency_checker_agentic.py `
  --target-root $TargetRoot `
  --config $Config `
  --seed $Seed `
  --output-dir $OutputDir `
  --extensions $Extensions
