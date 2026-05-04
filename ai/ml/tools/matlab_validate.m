% matlab_validate.m
%
% 합성 sine 기반 호흡 대역 FFT/PSD/bandpower reference 계산.
% Python(scipy.signal.welch)·extract.breathing_band_features 구현과 cross-check용
% golden output 생성.
%
% 본 스크립트는 학습/평가 결과를 포함하지 않는다.
% real CSI 성능 / 모델 성능 주장 X — synthetic sine 기반 정합성 검증 한정.
%
% 실행:
%   1) MATLAB Online Basic 접속 (https://matlab.mathworks.com)
%   2) 본 파일을 Current Folder 에 업로드 또는 신규 .m 으로 붙여넣기
%   3) Run (▶) 또는 F5
%   4) Current Folder 에 생성된 matlab_validate_reference.json 다운로드
%
% Welch 파라미터는 Python verifier 와 1:1 매칭 (window=symmetric hamming).

clear; clc;

% ---------- Welch 파라미터 (Python verifier 와 동일) ----------
fs              = 10;
n_samples       = 1024;
target_freq     = 0.25;
segment_length  = 256;
noverlap        = 128;
nfft            = 1024;
band_low        = 0.1;
band_high       = 0.5;

% ---------- 합성 sine ----------
t = (0:n_samples-1)' / fs;
x = sin(2 * pi * target_freq * t);

% ---------- pwelch ----------
% MATLAB hamming(L) 은 기본 symmetric. Python np.hamming(L) 도 symmetric → 일치.
window_vec = hamming(segment_length);
[pxx, f]   = pwelch(x, window_vec, noverlap, nfft, fs);

% ---------- band 내 peak ----------
mask     = (f >= band_low) & (f <= band_high);
f_band   = f(mask);
pxx_band = pxx(mask);
[peak_power, idx] = max(pxx_band);
peak_freq = f_band(idx);

% ---------- band power: rectangle / trapezoidal ----------
df              = f(2) - f(1);
band_power_rect = sum(pxx_band) * df;     % 단순 적분 — Python verifier 와 동일 정의
band_power_trap = trapz(f_band, pxx_band); % 비교 참고용

% ---------- console ----------
fprintf('peak_freq          = %.6f Hz\n', peak_freq);
fprintf('peak_power         = %.6f\n', peak_power);
fprintf('band_power_rect    = %.6f\n', band_power_rect);
fprintf('band_power_trap    = %.6f\n', band_power_trap);

% ---------- JSON 저장 ----------
result = struct( ...
    'runtime',         'MATLAB Online Basic', ...
    'fs',              fs, ...
    'n_samples',       n_samples, ...
    'target_freq_hz',  target_freq, ...
    'welch', struct( ...
        'window',          'hamming_symmetric', ...
        'segment_length',  segment_length, ...
        'noverlap',        noverlap, ...
        'nfft',            nfft), ...
    'band_low_hz',     band_low, ...
    'band_high_hz',    band_high, ...
    'peak_freq_hz',    peak_freq, ...
    'peak_power',      peak_power, ...
    'band_power_rect', band_power_rect, ...
    'band_power_trap', band_power_trap ...
);

fid = fopen('matlab_validate_reference.json', 'w');
fprintf(fid, '%s', jsonencode(result, 'PrettyPrint', true));
fclose(fid);

disp('saved: matlab_validate_reference.json');
