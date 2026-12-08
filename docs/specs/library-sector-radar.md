# Library citation explorer sector radar (FB-133)

Score candidates offline using TF-IDF cosine against the pooled seed text, Jaccard overlap of OpenAlex topics and concepts, and the count of directly linked seeds. The text, topic, and link weights are 45/35/20 when the candidate has an abstract and 25/55/20 otherwise. If both sides lack topics, divide the weighted sum by the remaining text and link weights. Use individual seed text affinities to choose sectors.

Plot the 30 highest integer scores in a fixed 400 × 400 Altair chart. The close, related, and broad rings begin at 60%, 35%, and 0% respectively. A single seed anchors the center and candidates follow publication order clockwise. For multiple seeds, use one sector per seed and place multi-seed papers at shared boundaries when possible. For links spanning only nonadjacent sectors, use the strongest linked sector and preserve the score's band. Only draw rays for the selected paper.

Display an overview and three shortcuts beside the chart. Selection exposes scores, metadata, and project and DOI actions. Keep the full paginated result list. Cover the calculation, geometry, and the three localized interfaces in pytest.
