"""Transform helpers for Maya nodes."""
def world_matrix(cmds, node):
    return cmds.xform(node, query=True, worldSpace=True, matrix=True)

def set_world_matrix(cmds, node, matrix):
    cmds.xform(node, worldSpace=True, matrix=matrix)
