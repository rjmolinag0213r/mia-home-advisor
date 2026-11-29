import heapq

def manhattan(a, b):
    return abs(a[0]-b[0]) + abs(a[1]-b[1])

def octile(a, b):
    dx, dy = abs(a[0]-b[0]), abs(a[1]-b[1])
    return max(dx, dy)

def astar(grid, start, goal, heuristic=manhattan):
    """A* search on a 2D grid. 0=free, 1=obstacle"""
    open_list = []
    heapq.heappush(open_list, (0+heuristic(start,goal), 0, start, [start]))
    visited = set()

    while open_list:
        f, g, node, path = heapq.heappop(open_list)
        if node == goal:
            return path, g
        if node in visited:
            continue
        visited.add(node)
        x, y = node
        for dx, dy in [(1,0),(-1,0),(0,1),(0,-1)]:
            nx, ny = x+dx, y+dy
            if 0<=nx<len(grid) and 0<=ny<len(grid[0]) and grid[nx][ny]==0:
                if (nx,ny) not in visited:
                    new_g = g+1
                    f = new_g + heuristic((nx,ny), goal)
                    heapq.heappush(open_list, (f, new_g, (nx,ny), path+[(nx,ny)]))
    return None, float("inf")
