#include <iostream>
#include <string>

#include "clustering_analysis.hpp"
#include "clustering_io.hpp"

int main(int argc, char* argv[]) {
    std::string folder;
    std::string input_mode = DEFAULT_INPUT_MODE;
    std::string dtype = DEFAULT_DTYPE;
    int column_idx = DEFAULT_COLUMN_IDX;

    for (int i = 1; i < argc; i++) {
        const std::string arg = argv[i];
        if ((arg == "-f" || arg == "--folder") && i + 1 < argc) {
            folder = argv[++i];
        } else if ((arg == "-i" || arg == "--input_mode") && i + 1 < argc) {
            input_mode = argv[++i];
        } else if ((arg == "-d" || arg == "--dtype") && i + 1 < argc) {
            dtype = argv[++i];
        } else if ((arg == "-c" || arg == "--column_idx") && i + 1 < argc) {
            column_idx = std::stoi(argv[++i]);
        } else {
            std::cerr << "Usage: clustering -f <folder> [-i tsv|raw] [-d f32|f64] [-c col]\n";
            return 1;
        }
    }

    if (folder.empty()) {
        std::cerr << "Error: -f/--folder is required.\n";
        return 1;
    }

    run_analysis(folder, input_mode, dtype, column_idx);
    return 0;
}
