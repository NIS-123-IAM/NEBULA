extends SceneTree
## Prints the Godot Engine's license and the licenses of the third-party parts
## compiled into it, for GODOT-LICENSE.txt in a build:
##
##   godot --headless --path godot --script res://../tools/godot_licenses.gd


func _initialize() -> void:
	var lines := PackedStringArray()
	lines.append("Godot Engine")
	lines.append("")
	lines.append(Engine.get_license_text())
	lines.append("")
	lines.append("Third-party parts of the Godot Engine")
	lines.append("")
	for part in Engine.get_copyright_info():
		lines.append("- %s" % part["name"])
		for piece in part["parts"]:
			for holder in piece["copyright"]:
				lines.append("    Copyright %s" % holder)
			lines.append("    License: %s" % piece["license"])
	var licenses := Engine.get_license_info()
	for name in licenses:
		lines.append("")
		lines.append("License: %s" % name)
		lines.append("")
		lines.append(licenses[name])
	print("GODOT-LICENSES-BEGIN")
	print("\n".join(lines))
	print("GODOT-LICENSES-END")
	quit(0)
