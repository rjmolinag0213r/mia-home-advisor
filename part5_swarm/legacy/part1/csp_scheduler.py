def mrv_variable(domains):
    """Minimum Remaining Values heuristic"""
    return min(domains, key=lambda v: len(domains[v]))

def consistent(var, val, assignment, constraints):
    for (x,y),check in constraints:
        if var == x and y in assignment:
            if not check(val, assignment[y]):
                return False
        if var == y and x in assignment:
            if not check(assignment[x], val):
                return False
    return True

def backtrack(assignment, domains, constraints):
    if len(assignment) == len(domains):
        return assignment
    var = mrv_variable({v:domains[v] for v in domains if v not in assignment})
    for val in domains[var]:
        if consistent(var,val,assignment,constraints):
            assignment[var] = val
            result = backtrack(assignment,domains,constraints)
            if result: return result
            assignment.pop(var)
    return None
