import json
from pathlib import Path
from search import astar, manhattan
from csp_scheduler import backtrack

def load_map(path):
    with open(path, encoding="utf-8") as f:
        return [[int(x) for x in line.strip().split(',')] for line in f]

def main():
    project_dir = Path(__file__).parent
    grid = load_map(project_dir / "campus_map_small.csv")
    jobs = json.loads((project_dir / "sample_jobs.json").read_text(encoding="utf-8"))

    for job in jobs:
        start, goal = tuple(job["start"]), tuple(job["goal"])
        path, cost = astar(grid,start,goal,heuristic=manhattan)
        job["route_cost"] = cost
        job["route"] = path

    domains = {j["id"]: list(j["available_slots"]) for j in jobs}
    constraints = []
    def not_overlap(t1, t2): return t1 != t2
    for i,j in [(a,b) for a in domains for b in domains if a<b]:
        if next(job for job in jobs if job["id"] == i)["resource_id"] == next(job for job in jobs if job["id"] == j)["resource_id"]:
            constraints.append(((i,j), not_overlap))
    schedule = backtrack({}, domains, constraints)

    for job in jobs:
        print(f"{job['id']}: cost={job['route_cost']}, slot={schedule[job['id']]}, route={job['route']}")
    print("Final Schedule:", schedule)

if __name__=="__main__":
    main()
