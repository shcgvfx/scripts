import maya.cmds as cmds

cmds.shelfButton(
    parent="Custom",
    label="Script Editor",
    annotation="Open Maya's native Script Editor (separate from MCA Editor)",
    image1="commandButton.png",
    sourceType="mel",
    command='tearOffPanel "Script Editor" "scriptEditorPanel" true;',
)
