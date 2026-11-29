import { defineRailway, github, project, service } from "railway/iac";
// This repository manages only its own resources in the environment. Other
// repositories export their own partial name.
// See https://docs.railway.com/infrastructure-as-code#multi-repo-projects
export const partial = "mia-home-advisor";
export default defineRailway(() => {
  const miaHomeAdvisor = service("mia-home-advisor", {
    source: github("rjmolinag0213r/mia-home-advisor", { branch: "main", checkSuites: false }),
    build: { buildEnvironment: "V3", builder: "RAILPACK" },
    start: "python run_ui.py --host 0.0.0.0 --strict-port",
    healthcheck: "/api/public",
    healthcheckTimeout: 120,
    replicas: { "us-east4-eqdc4a": 1 },
  });

  return project("mia-home-advisor", {
    variables: { managed: false },
    resources: [miaHomeAdvisor],
  });
});
