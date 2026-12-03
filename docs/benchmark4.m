%% BENCHMARK 4: Advanced IIR Digital Filter Design
% Analogue Butterworth design using the bilinear transformation.
%
% Tests:
%   1. Analogue Butterworth filter design
%   2. Bilinear transformation
%   3. Comparison with direct digital Butterworth design
%   4. Pole-zero analysis and stability
%   5. Frequency response
%   6. Impulse response
%   7. Time-domain filtering
%   8. Single-sided FFT analysis

clear;
clc;
close all;

%% 1. Simulation Parameters

rng(42, 'twister');

fs = 2000;
T = 2;
t = 0:1/fs:T-1/fs;

N = length(t);

% Signal components
f_signal = 50;
f_noise1 = 300;
f_noise2 = 650;

% Composite input signal
x_signal = sin(2*pi*f_signal*t);
x_noise1 = 0.6*sin(2*pi*f_noise1*t);
x_noise2 = 0.4*sin(2*pi*f_noise2*t);
noise = 0.25*randn(size(t));

x = x_signal + x_noise1 + x_noise2 + noise;

%% 2. Analogue Butterworth Filter Design

filter_order = 5;
fc = 120;

% Prewarp the digital cutoff frequency
Omega_c = 2*fs*tan(pi*fc/fs);

% Design analogue Butterworth low-pass filter
[ba, aa] = butter(filter_order, Omega_c, 's');

%% 3. Bilinear Transformation

% Convert analogue filter to digital filter
[bz, az] = bilinear(ba, aa, fs);

% Design a direct digital Butterworth filter for comparison
[b_ref, a_ref] = butter(filter_order, fc/(fs/2), 'low');

% Compare filter coefficients
coefficient_error_b = max(abs(bz - b_ref));
coefficient_error_a = max(abs(az - a_ref));

fprintf('\n===== FILTER COEFFICIENT COMPARISON =====\n');
fprintf('Maximum numerator coefficient error: %.12e\n', ...
    coefficient_error_b);
fprintf('Maximum denominator coefficient error: %.12e\n', ...
    coefficient_error_a);

%% 4. Pole-Zero Analysis and Stability

[z, p, k] = tf2zp(bz, az);

fprintf('\n===== POLE-ZERO ANALYSIS =====\n');
fprintf('Number of zeros: %d\n', length(z));
fprintf('Number of poles: %d\n', length(p));
fprintf('Filter gain: %.8f\n', k);

% A digital IIR filter is stable if all poles lie inside the unit circle
pole_magnitudes = abs(p);
is_stable = all(pole_magnitudes < 1);

fprintf('Maximum pole magnitude: %.8f\n', max(pole_magnitudes));
fprintf('Filter stability: %s\n', string(is_stable));

%% 5. Filter the Input Signal

y = filter(bz, az, x);

%% 6. Frequency Response

[H, f] = freqz(bz, az, 2048, fs);

magnitude_db = 20*log10(abs(H) + eps);
phase_response = unwrap(angle(H));

%% 7. Impulse Response

[impulse_response, impulse_samples] = impz(bz, az, 64);

%% 8. Single-Sided FFT Analysis

nfft = 2^nextpow2(N);

X = fft(x, nfft);
Y = fft(y, nfft);

P2_x = abs(X/N);
P2_y = abs(Y/N);

P1_x = P2_x(1:nfft/2+1);
P1_y = P2_y(1:nfft/2+1);

P1_x(2:end-1) = 2*P1_x(2:end-1);
P1_y(2:end-1) = 2*P1_y(2:end-1);

f_fft = fs*(0:nfft/2)/nfft;

%% 9. Plot 1: Input and Filtered Output

figure('Name', 'Time-Domain Filtering');

subplot(2,1,1);
plot(t, x, 'b');
grid on;
title('Original Noisy Input Signal');
xlabel('Time (s)');
ylabel('Amplitude');

subplot(2,1,2);
plot(t, y, 'r');
grid on;
title('Filtered Output Signal');
xlabel('Time (s)');
ylabel('Amplitude');

%% 10. Plot 2: Magnitude and Phase Response

figure('Name', 'Frequency Response');

subplot(2,1,1);
plot(f, magnitude_db, 'b', 'LineWidth', 1.2);
grid on;
title('Butterworth Magnitude Response');
xlabel('Frequency (Hz)');
ylabel('Magnitude (dB)');
xline(fc, '--r', 'Cutoff Frequency');

subplot(2,1,2);
plot(f, phase_response, 'm', 'LineWidth', 1.2);
grid on;
title('Butterworth Phase Response');
xlabel('Frequency (Hz)');
ylabel('Phase (radians)');

%% 11. Plot 3: Pole-Zero Plot

figure('Name', 'Pole-Zero Plot');

zplane(bz, az);
grid on;
title('Digital Butterworth Filter Pole-Zero Plot');

%% 12. Plot 4: Impulse Response

figure('Name', 'Impulse Response');

stem(impulse_samples, impulse_response);
grid on;
title('Digital Filter Impulse Response');
xlabel('Sample Number');
ylabel('Amplitude');

%% 13. Plot 5: Input and Output Frequency Spectrum

figure('Name', 'Frequency Spectrum');

subplot(2,1,1);
plot(f_fft, P1_x, 'b');
grid on;
title('Input Signal Single-Sided Amplitude Spectrum');
xlabel('Frequency (Hz)');
ylabel('Amplitude');
xlim([0 fs/2]);

subplot(2,1,2);
plot(f_fft, P1_y, 'r');
grid on;
title('Filtered Signal Single-Sided Amplitude Spectrum');
xlabel('Frequency (Hz)');
ylabel('Amplitude');
xlim([0 fs/2]);

%% 14. Final Summary

fprintf('\n===== SIMULATION SUMMARY =====\n');
fprintf('Sampling frequency: %d Hz\n', fs);
fprintf('Filter order: %d\n', filter_order);
fprintf('Cutoff frequency: %d Hz\n', fc);
fprintf('Desired signal frequency: %d Hz\n', f_signal);
fprintf('Interference frequencies: %d Hz and %d Hz\n', ...
    f_noise1, f_noise2);
fprintf('Number of generated figures: 5\n');

if is_stable
    fprintf('Result: The designed digital filter is stable.\n');
else
    fprintf('Result: The designed digital filter is unstable.\n');
end
