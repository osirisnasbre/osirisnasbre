// Extracted from Skyline fetch.go. The caller provides the calendar offline.
package github

import "time"

// Day is one square of the contribution graph.
type Day struct {
	Date  time.Time
	Count int
	Level int // 0-4, matching GitHub's four quartiles plus "none"
}

// Calendar is a year of contributions grouped by week (Sunday first).
type Calendar struct {
	Login string
	Total int
	Weeks [][]Day
}
