%% BENCHMARK 5: filter, ifft, and freqz Semantics
% Focused native-transpiler benchmark.
%
% Coverage:
%   FILTER
%     1. Default zero-state filtering of a row vector
%     2. Nonzero initial conditions and returned final state
%     3. Column-vector orientation
%     4. Matrix filtering along explicit dimensions
%     5. Complex-valued input and coefficients
%   IFFT
%     6. Default inverse transform
%     7. Explicit transform length: zero-padding and truncation
%     8. Explicit transform dimension
%     9. Empty transform-length placeholder with explicit dimension
%    10. Row/column and matrix output shapes
%   FREQZ
%    11. Default frequency grid
%    12. Explicit point count and sampling frequency
%    13. Explicit frequency vector
%    14. Whole-circle frequency response
%    15. Complex coefficients and output orientation
%
% The benchmark deliberately reports observable values and sizes.
% It does not replace focused unit tests or define every supported form.

clear;
clc;

%% 1. FILTER: default zero initial conditions, row input

b = [0.5 0.5];
a = [1 -0.25];
x_row = [1 2 3 4 5];

y_filter_default = filter(b, a, x_row);

fprintf('\nFILTER / default row input\n');
disp(y_filter_default);
disp(size(y_filter_default));

%% 2. FILTER: nonzero initial conditions and final state

zi = [0.75];
[y_filter_state, zf] = filter(b, a, x_row, zi);

fprintf('\nFILTER / nonzero initial state\n');
disp(y_filter_state);
fprintf('Final state: ');
disp(zf);

%% 3. FILTER: column-vector orientation

x_col = x_row.';
y_filter_col = filter(b, a, x_col);

fprintf('\nFILTER / column input\n');
disp(y_filter_col);
disp(size(y_filter_col));

%% 4. FILTER: matrix input along explicit dimensions

x_matrix = [1 2 3 4; 5 6 7 8; 9 10 11 12];

y_filter_dim1 = filter(b, a, x_matrix, [], 1);
y_filter_dim2 = filter(b, a, x_matrix, [], 2);

fprintf('\nFILTER / matrix, dimension 1\n');
disp(y_filter_dim1);
disp(size(y_filter_dim1));

fprintf('\nFILTER / matrix, dimension 2\n');
disp(y_filter_dim2);
disp(size(y_filter_dim2));

%% 5. FILTER: complex input and coefficients

b_complex = [1 + 1i, 0.5 - 0.25i];
a_complex = [1, -0.2 + 0.1i];
x_complex = [1 + 2i, 2 - 1i, -1 + 0.5i, 0.25 - 0.75i];

y_filter_complex = filter(b_complex, a_complex, x_complex);

fprintf('\nFILTER / complex values\n');
disp(y_filter_complex);

%% 6. IFFT: default inverse transform

X = [4, 1 + 2i, 2, 1 - 2i];
x_ifft_default = ifft(X);

fprintf('\nIFFT / default\n');
disp(x_ifft_default);
disp(size(x_ifft_default));

%% 7. IFFT: explicit length, zero-padding and truncation

x_ifft_padded = ifft(X, 8);
x_ifft_truncated = ifft(X, 2);

fprintf('\nIFFT / zero-padded to length 8\n');
disp(x_ifft_padded);
disp(size(x_ifft_padded));

fprintf('\nIFFT / truncated to length 2\n');
disp(x_ifft_truncated);
disp(size(x_ifft_truncated));

%% 8. IFFT: explicit transform dimension

X_matrix = [1 2 3 4; 5 6 7 8; 9 10 11 12];

x_ifft_dim1 = ifft(X_matrix, [], 1);
x_ifft_dim2 = ifft(X_matrix, [], 2);

fprintf('\nIFFT / matrix, dimension 1\n');
disp(x_ifft_dim1);
disp(size(x_ifft_dim1));

fprintf('\nIFFT / matrix, dimension 2\n');
disp(x_ifft_dim2);
disp(size(x_ifft_dim2));

%% 9. IFFT: empty length placeholder with explicit dimension

x_ifft_empty_n = ifft(X_matrix, [], 2);

fprintf('\nIFFT / empty length, explicit dimension 2\n');
disp(x_ifft_empty_n);
disp(size(x_ifft_empty_n));

%% 10. IFFT: column-vector orientation and complex data

X_col = X.';
x_ifft_col = ifft(X_col);

fprintf('\nIFFT / column input\n');
disp(x_ifft_col);
disp(size(x_ifft_col));

%% 11. FREQZ: default frequency grid

b_freqz = [0.25 0.5 0.25];
a_freqz = [1 -0.4 0.12];

[H_default, W_default] = freqz(b_freqz, a_freqz);

fprintf('\nFREQZ / default grid\n');
fprintf('H size: ');
disp(size(H_default));
fprintf('W size: ');
disp(size(W_default));
fprintf('First response values: ');
disp(H_default(1:4));

%% 12. FREQZ: explicit point count and sampling frequency

[H_count_fs, F_count_fs] = freqz(b_freqz, a_freqz, 64, 8000);

fprintf('\nFREQZ / 64 points at 8 kHz\n');
fprintf('H size: ');
disp(size(H_count_fs));
fprintf('F size: ');
disp(size(F_count_fs));
fprintf('Frequency endpoints: ');
disp([F_count_fs(1), F_count_fs(end)]);

%% 13. FREQZ: explicit frequency vector

w = [0, pi/8, pi/4, pi/2, 3*pi/4, pi];
[H_at_w, W_at_w] = freqz(b_freqz, a_freqz, w);

fprintf('\nFREQZ / explicit radian-frequency vector\n');
disp(H_at_w);
disp(W_at_w);
disp(size(H_at_w));
disp(size(W_at_w));

%% 14. FREQZ: whole-circle response

[H_whole, F_whole] = freqz(b_freqz, a_freqz, 64, 'whole', 8000);

fprintf('\nFREQZ / whole circle\n');
fprintf('H size: ');
disp(size(H_whole));
fprintf('F size: ');
disp(size(F_whole));
fprintf('Frequency endpoints: ');
disp([F_whole(1), F_whole(end)]);

%% 15. FREQZ: complex coefficients and row/column inputs

b_freqz_complex = [1 + 0.5i, 0.25 - 0.1i];
a_freqz_complex = [1, -0.3 + 0.2i];

[H_complex, W_complex] = freqz(b_freqz_complex, a_freqz_complex, 32);

fprintf('\nFREQZ / complex coefficients\n');
disp(H_complex(1:5));
disp(size(H_complex));
disp(size(W_complex));

fprintf('\nBENCHMARK 5 COMPLETE\n');
