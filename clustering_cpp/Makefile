# make && ./clustering -f <folder> [-i tsv|raw] [-d f32|f64] [-c col]

SRCS = \
	clustering_main.cpp \
	clustering_analysis.cpp \
	clustering_io.cpp \
	clustering_compress.cpp \
	clustering_features.cpp \
	clustering_hierarchical.cpp \
	clustering_metrics.cpp \
	clustering_pick.cpp

.PHONY: all clean

all: clustering

clustering: $(SRCS)
	g++ -std=c++17 -O3 -fopenmp -I. -o clustering $(SRCS) -lzstd

clean:
	rm -f clustering
