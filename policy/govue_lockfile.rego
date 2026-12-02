# Rule: the post upgrade commands of govue-lockfile.json and the allowed
# patterns of RENOVATE_ALLOWED_COMMANDS in reusable-renovate.yaml are the
# same set. Run with --combine, so both files are one input array.
#
#   conftest test --combine --policy policy \
#     govue-lockfile.json .github/workflows/reusable-renovate.yaml
package main

import rego.v1

preset := [f.contents | some f in input; endswith(f.path, "govue-lockfile.json")][0]

workflow := [f.contents | some f in input; endswith(f.path, "reusable-renovate.yaml")][0]

renovate_step := [s | some s in workflow.jobs.renovate.steps; s.name == "Self-hosted Renovate"][0]

allowed := {p | some p in json.unmarshal(renovate_step.env.RENOVATE_ALLOWED_COMMANDS)}

# Every command of every package rule, plus a top level one if it ever appears.
commands contains c if some c in preset.postUpgradeTasks.commands

commands contains c if {
	some rule in preset.packageRules
	some c in rule.postUpgradeTasks.commands
}

# The allowed pattern of a command: the command between anchors. That a
# command holds no regex metacharacter is checked by
# scripts/renovate-post-upgrade_test.sh, not here.
pattern_of(c) := sprintf("^%s$", [c])

deny contains msg if {
	some c in commands
	not pattern_of(c) in allowed
	msg := sprintf("govue-lockfile.json sets the command '%s', but RENOVATE_ALLOWED_COMMANDS has no pattern '%s'", [c, pattern_of(c)])
}

deny contains msg if {
	some p in allowed
	not p in {pattern_of(c) | some c in commands}
	msg := sprintf("RENOVATE_ALLOWED_COMMANDS allows '%s', but no command of govue-lockfile.json equals it", [p])
}

deny contains msg if {
	count(commands) == 0
	msg := "govue-lockfile.json sets no post upgrade command"
}
