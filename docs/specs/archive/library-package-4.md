# Library Package 4 (FB-127)

Add a collapsible citation map above the Snowball result table. Use the complete cached
graph for the selected run, regardless of table filters. Keep every resolved seed and
rank neighbours by overlap, citations, then year. The display caps the graph at 28 nodes and
keeps every edge between retained nodes. Arrowheads point from the citing paper to the cited one.

Use Streamlit's native ECharts graph with three legend categories and three node sizes.
Display the chart beside the selected paper's details in a 150 px region. Show the paper's
title, year, and citations. For a neighbour, also show the overlap fraction and matched seed
titles. Keep the chart collapsed by default. Show localized guidance when there is no run
or when the selected graph has no edges. Keep the existing Library theme.
