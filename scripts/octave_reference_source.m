% Independent numerical reference fixture for the bounded transpiler subset.
row = [1 2 3];
column = [1; 2; 3];
matrix = [1 2; 3 4];
row_transposed = row';
column_transposed = column';
matrix_transposed = matrix';
matrix_nonconjugate_transposed = matrix.';
linear_column = matrix(:);
selected_row = row(2:3);
row(2) = 9;
colon_values = 0:0.25:1;
elementwise_product = matrix .* [2 3; 4 5];
left_division = [2 4] .\ [8 12];
logical_mask = [1 0 1] > 0;
selection_source = [10 20 30];
logical_selection = selection_source(logical_mask);
