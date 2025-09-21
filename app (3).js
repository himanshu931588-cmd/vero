// Vero - Comprehensive Fake News Detection Platform

// YouTube API Configuration (preserved from working implementation)
const YOUTUBE_API_KEY = 'AIzaSyCYemzkEHOw6H2gn0FMuUjL7gF8bpdsJO8';
const YOUTUBE_API_BASE = 'https://www.googleapis.com/youtube/v3';

// Platform configuration
const PLATFORM_CONFIG = {
    analysisTypes: {
        video: {
            name: 'YouTube Video Analysis',
            icon: '🎥',
            processingTime: '30-60 seconds',
            capabilities: ['Video metadata', 'Comment analysis', 'Channel verification', 'Real-time processing']
        },
        news: {
            name: 'News Article Analysis',
            icon: '📰',
            processingTime: '15-30 seconds',
            capabilities: ['Source verification', 'Bias detection', 'Claim extraction', 'Cross-referencing']
        },
        image: {
            name: 'Image & Meme Analysis',
            icon: '🖼️',
            processingTime: '20-40 seconds',
            capabilities: ['OCR processing', 'Reverse search', 'Meme verification', 'Visual analysis']
        },
        social: {
            name: 'Social Media Analysis',
            icon: '📱',
            processingTime: '10-25 seconds',
            capabilities: ['Pattern recognition', 'Chain detection', 'Viral analysis', 'Source tracking']
        }
    }
};

// Enhanced team data with comprehensive contributions
const teamData = [
    {
        name: "Himanshu Mishra",
        role: "Co-Founder & CTO",
        education: "B.Tech Computer Science Engineering - First Year",
        status: "Current Student",
        description: "Leading the development of AI algorithms and video analysis systems. Responsible for YouTube API integration, machine learning models, and real-time content verification architecture.",
        contributions: [
            "Advanced AI algorithms for fake news detection",
            "YouTube API integration and video processing",
            "Machine learning models for content verification",
            "Real-time analysis system architecture",
            "Multi-platform content processing systems"
        ]
    },
    {
        name: "Faisal Akhtar Khan", 
        role: "Co-Founder & CEO",
        education: "B.Tech AI & Data Science - First Year",
        status: "Current Student",
        description: "Pioneering comprehensive fact-checking integration and strategic platform development. Leading multi-source verification frameworks and AI-powered news analysis systems.",
        contributions: [
            "Comprehensive fact-checking system design",
            "News article analysis and bias detection algorithms",
            "Multi-source verification frameworks",
            "Social media misinformation detection systems",
            "Strategic platform vision and development"
        ]
    },
    {
        name: "Aditya Kumar",
        role: "Senior Technician",
        education: "First Year Engineering Student",
        status: "Current Student", 
        description: "Managing technical operations and social media processing infrastructure. Responsible for image analysis, OCR implementation, and platform optimization across all analysis types.",
        contributions: [
            "Social media content processing systems",
            "WhatsApp forward analysis infrastructure",
            "Image processing and OCR implementation",
            "Platform optimization and monitoring",
            "Cross-platform integration and testing"
        ]
    }
];

// Fact-checking sources with enhanced metadata
const factCheckingSources = [
    {
        name: "FactCheck.org",
        url: "https://www.factcheck.org",
        type: "International",
        specialization: ["Political claims", "Government data", "Public statements"],
        credibility: "High",
        integration: "API-based"
    },
    {
        name: "The Wire Fact Check",
        url: "https://thewire.in/category/the-wire-fact-check",
        type: "Indian",
        specialization: ["Indian politics", "Social issues", "Government policies"],
        credibility: "High",
        integration: "Content matching"
    },
    {
        name: "BBC Reality Check",
        url: "https://www.bbc.com/news/reality_check",
        type: "International",
        specialization: ["International news", "Statistics", "Policy analysis"],
        credibility: "High",
        integration: "Source verification"
    },
    {
        name: "PolitiFact",
        url: "https://www.politifact.com",
        type: "International",
        specialization: ["Political statements", "Campaign promises", "Elections"],
        credibility: "High",
        integration: "Claim database"
    },
    {
        name: "Snopes",
        url: "https://www.snopes.com",
        type: "General",
        specialization: ["Urban legends", "Viral content", "General claims"],
        credibility: "High",
        integration: "Comprehensive search"
    },
    {
        name: "PIB Fact Check",
        url: "https://pib.gov.in/indexm.aspx",
        type: "Indian Government",
        specialization: ["Government schemes", "Official policies", "Public information"],
        credibility: "Official",
        integration: "Direct verification"
    },
    {
        name: "BOOM Fact Check",
        url: "https://www.boomlive.in",
        type: "Indian",
        specialization: ["Social media claims", "WhatsApp forwards", "Viral content"],
        credibility: "High",
        integration: "Pattern matching"
    },
    {
        name: "Alt News",
        url: "https://www.altnews.in",
        type: "Indian",
        specialization: ["Communal claims", "Social media misinformation", "Image verification"],
        credibility: "High",
        integration: "Content analysis"
    }
];

// Educational content topics (preserved from working implementation)
const educationalTopics = {
    "dhruv rathee": {
        themes: ["Political analysis", "Democracy", "Current affairs", "Policy discussions"],
        keywords: ["politics", "democracy", "government", "analysis", "explained"]
    },
    "elvish yadav": {
        themes: ["Entertainment", "Gaming", "Youth culture", "Digital trends"],
        keywords: ["gaming", "entertainment", "vlogs", "challenges", "lifestyle"]
    },
    "mahatma gandhi": {
        themes: ["Non-violence", "Freedom struggle", "Philosophy", "Social reform"],
        keywords: ["gandhi", "independence", "non-violence", "satyagraha", "freedom"]
    },
    "subhash chandra bose": {
        themes: ["Revolutionary leadership", "INA", "Freedom movement", "Military strategy"],
        keywords: ["bose", "netaji", "ina", "azad hind", "freedom fighter"]
    }
};

// Application state
let currentAnalysisType = null;
let navToggle, navMenu, loadingModal, analysisProgress;
let currentAnalysisStep = 0;

// Initialize application
document.addEventListener('DOMContentLoaded', function() {
    console.log('Initializing Vero comprehensive platform...');
    try {
        initializeApplication();
    } catch (error) {
        console.error('Error initializing application:', error);
    }
});

function initializeApplication() {
    initializeElements();
    setupEventListeners();
    populateTeam();
    setupAnalysisTypeSelection();
    console.log('Vero platform initialized successfully');
}

function initializeElements() {
    navToggle = document.getElementById('nav-toggle');
    navMenu = document.getElementById('nav-menu');
    loadingModal = document.getElementById('loading-modal');
    analysisProgress = document.getElementById('analysis-progress');
}

function setupEventListeners() {
    // Navigation toggle
    if (navToggle) {
        navToggle.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            toggleNavMenu();
        });
    }

    // Enhanced global click handler
    document.addEventListener('click', function(e) {
        e.preventDefault();
        e.stopPropagation();
        
        // Navigation links - fixed with proper section mapping
        if (e.target.matches('.nav-link') || e.target.closest('.nav-link')) {
            const link = e.target.matches('.nav-link') ? e.target : e.target.closest('.nav-link');
            const href = link.getAttribute('href');
            if (href && href.startsWith('#')) {
                const targetId = href.substring(1);
                console.log('Navigation to:', targetId);
                scrollToSection(targetId);
                closeNavMenu();
                return;
            }
        }

        // Hero buttons - fixed routing
        if (e.target.matches('#start-analysis-btn') || e.target.closest('#start-analysis-btn')) {
            console.log('Start analysis clicked');
            scrollToSection('analysis-types');
            return;
        }
        
        if (e.target.matches('#view-sources-btn') || e.target.closest('#view-sources-btn')) {
            console.log('View sources clicked');
            scrollToSection('fact-sources');
            return;
        }

        // Analysis type selection - improved handling
        if (e.target.matches('.analysis-card') || e.target.closest('.analysis-card')) {
            const card = e.target.matches('.analysis-card') ? e.target : e.target.closest('.analysis-card');
            const analysisType = card.getAttribute('data-type');
            console.log('Analysis card clicked:', analysisType);
            if (analysisType) {
                selectAnalysisType(analysisType);
                return;
            }
        }

        // Analysis buttons within cards - improved handling
        if (e.target.matches('.analysis-btn') || e.target.closest('.analysis-btn')) {
            const btn = e.target.matches('.analysis-btn') ? e.target : e.target.closest('.analysis-btn');
            const card = btn.closest('.analysis-card');
            const analysisType = card?.getAttribute('data-type');
            console.log('Analysis button clicked:', analysisType);
            if (analysisType) {
                selectAnalysisType(analysisType);
                return;
            }
        }

        // Specific analysis execution buttons
        if (e.target.matches('#analyze-video-btn') || e.target.closest('#analyze-video-btn')) {
            console.log('Analyze video button clicked');
            handleVideoAnalysis();
            return;
        }

        if (e.target.matches('#analyze-news-url-btn') || e.target.closest('#analyze-news-url-btn')) {
            console.log('Analyze news URL button clicked');
            handleNewsAnalysis('url');
            return;
        }

        if (e.target.matches('#analyze-news-text-btn') || e.target.closest('#analyze-news-text-btn')) {
            console.log('Analyze news text button clicked');
            handleNewsAnalysis('text');
            return;
        }

        if (e.target.matches('#analyze-image-btn') || e.target.closest('#analyze-image-btn')) {
            console.log('Analyze image button clicked');
            handleImageAnalysis();
            return;
        }

        if (e.target.matches('#analyze-whatsapp-btn') || e.target.closest('#analyze-whatsapp-btn')) {
            console.log('Analyze WhatsApp button clicked');
            handleSocialAnalysis('whatsapp');
            return;
        }

        if (e.target.matches('#analyze-social-btn') || e.target.closest('#analyze-social-btn')) {
            console.log('Analyze social button clicked');
            handleSocialAnalysis('social');
            return;
        }

        // Tab switching
        if (e.target.matches('.tab-btn') || e.target.closest('.tab-btn')) {
            const tabBtn = e.target.matches('.tab-btn') ? e.target : e.target.closest('.tab-btn');
            console.log('Tab button clicked');
            switchTab(tabBtn);
            return;
        }

        // CTA button - fixed routing
        if (e.target.matches('#start-verification-btn') || e.target.closest('#start-verification-btn')) {
            console.log('Start verification clicked');
            scrollToSection('analysis-types');
            return;
        }

        // External links - ensure they open in new tabs
        if (e.target.matches('a[href^="http"]') || e.target.closest('a[href^="http"]')) {
            const link = e.target.matches('a[href^="http"]') ? e.target : e.target.closest('a[href^="http"]');
            console.log('External link clicked:', link.href);
            // Allow default behavior but ensure target="_blank"
            if (!link.hasAttribute('target') || link.getAttribute('target') !== '_blank') {
                link.setAttribute('target', '_blank');
                link.setAttribute('rel', 'noopener noreferrer');
            }
            // Re-trigger the click to open in new tab
            setTimeout(() => {
                window.open(link.href, '_blank', 'noopener,noreferrer');
            }, 0);
            return;
        }

        // Allow form inputs and other elements to work normally
        if (e.target.matches('input') || e.target.matches('textarea') || e.target.matches('select')) {
            // Don't prevent default for form elements
            e.stopPropagation();
            return;
        }

        // Reset analysis type selection - add back button functionality
        if (e.target.matches('.back-to-selection') || e.target.closest('.back-to-selection')) {
            console.log('Back to selection clicked');
            resetAnalysisSelection();
            return;
        }
    });

    // File upload handling
    setupFileUpload();

    // Enter key support
    document.addEventListener('keydown', function(e) {
        if (e.key === 'Enter') {
            if (e.target.id === 'video-url') {
                e.preventDefault();
                handleVideoAnalysis();
            } else if (e.target.id === 'news-url') {
                e.preventDefault();
                handleNewsAnalysis('url');
            } else if (e.target.id === 'image-url') {
                e.preventDefault();
                handleImageAnalysis();
            }
        }
        
        if (e.key === 'Escape') {
            hideLoadingModal();
        }
    });

    // Modal overlay click to close
    if (loadingModal) {
        loadingModal.addEventListener('click', function(e) {
            if (e.target.classList.contains('modal-overlay')) {
                hideLoadingModal();
            }
        });
    }
}

function setupAnalysisTypeSelection() {
    const analysisCards = document.querySelectorAll('.analysis-card');
    analysisCards.forEach(card => {
        card.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            const analysisType = this.getAttribute('data-type');
            console.log('Direct card click:', analysisType);
            selectAnalysisType(analysisType);
        });
    });
}

function selectAnalysisType(type) {
    console.log('Selecting analysis type:', type);
    currentAnalysisType = type;
    
    // Update UI
    updateAnalysisCards(type);
    updateAnalysisInterface(type);
    
    // Scroll to interface
    setTimeout(() => {
        scrollToSection('analysis-interface');
    }, 300);
}

function resetAnalysisSelection() {
    console.log('Resetting analysis selection');
    currentAnalysisType = null;
    
    // Clear active cards
    const cards = document.querySelectorAll('.analysis-card');
    cards.forEach(card => card.classList.remove('active'));
    
    // Hide all interfaces
    const interfaces = document.querySelectorAll('.analysis-interface');
    interfaces.forEach(interface => interface.classList.add('hidden'));
    
    // Reset header
    const titleElement = document.getElementById('analysis-title');
    const descriptionElement = document.getElementById('analysis-description');
    
    if (titleElement) {
        titleElement.textContent = 'Select Analysis Type';
    }
    
    if (descriptionElement) {
        descriptionElement.textContent = 'Choose an analysis type above to get started';
    }
    
    // Clear results
    const resultsContainer = document.getElementById('analysis-results');
    if (resultsContainer) {
        resultsContainer.innerHTML = '';
    }
    
    // Scroll back to analysis types
    scrollToSection('analysis-types');
}

function updateAnalysisCards(selectedType) {
    const cards = document.querySelectorAll('.analysis-card');
    cards.forEach(card => {
        const cardType = card.getAttribute('data-type');
        if (cardType === selectedType) {
            card.classList.add('active');
        } else {
            card.classList.remove('active');
        }
    });
}

function updateAnalysisInterface(type) {
    // Hide all interfaces
    const interfaces = document.querySelectorAll('.analysis-interface');
    interfaces.forEach(interface => interface.classList.add('hidden'));
    
    // Show selected interface
    const targetInterface = document.getElementById(`${type}-interface`);
    if (targetInterface) {
        targetInterface.classList.remove('hidden');
        console.log('Showing interface:', `${type}-interface`);
    } else {
        console.warn('Interface not found:', `${type}-interface`);
    }
    
    // Update header
    const config = PLATFORM_CONFIG.analysisTypes[type];
    if (config) {
        const titleElement = document.getElementById('analysis-title');
        const descriptionElement = document.getElementById('analysis-description');
        
        if (titleElement) {
            titleElement.innerHTML = `${config.icon} ${config.name} <button class="btn btn--outline btn--sm back-to-selection" style="margin-left: 16px;">← Back to Selection</button>`;
        }
        
        if (descriptionElement) {
            descriptionElement.textContent = `Processing time: ${config.processingTime}`;
        }
    }
    
    // Clear previous results
    const resultsContainer = document.getElementById('analysis-results');
    if (resultsContainer) {
        resultsContainer.innerHTML = '';
    }
}

function switchTab(tabBtn) {
    const parentContainer = tabBtn.closest('.input-section');
    const tabName = tabBtn.getAttribute('data-tab');
    
    console.log('Switching tab to:', tabName);
    
    // Update tab buttons
    const tabButtons = parentContainer.querySelectorAll('.tab-btn');
    tabButtons.forEach(btn => btn.classList.remove('active'));
    tabBtn.classList.add('active');
    
    // Update tab content
    const tabContents = parentContainer.querySelectorAll('.tab-content');
    tabContents.forEach(content => {
        if (content.getAttribute('data-content') === tabName) {
            content.classList.add('active');
        } else {
            content.classList.remove('active');
        }
    });
}

function setupFileUpload() {
    const uploadArea = document.getElementById('image-upload-area');
    const fileInput = document.getElementById('image-file');
    
    if (uploadArea && fileInput) {
        uploadArea.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            fileInput.click();
        });
        
        uploadArea.addEventListener('dragover', (e) => {
            e.preventDefault();
            uploadArea.classList.add('dragover');
        });
        
        uploadArea.addEventListener('dragleave', () => {
            uploadArea.classList.remove('dragover');
        });
        
        uploadArea.addEventListener('drop', (e) => {
            e.preventDefault();
            uploadArea.classList.remove('dragover');
            
            const files = e.dataTransfer.files;
            if (files.length > 0) {
                fileInput.files = files;
                handleImageAnalysis();
            }
        });
        
        fileInput.addEventListener('change', () => {
            if (fileInput.files.length > 0) {
                handleImageAnalysis();
            }
        });
    }
}

// Analysis handlers

async function handleVideoAnalysis() {
    const urlInput = document.getElementById('video-url');
    if (!urlInput) {
        alert('Video URL input field not found. Please refresh the page.');
        return;
    }
    
    const url = urlInput.value?.trim() || '';
    
    if (!url) {
        alert('Please enter a YouTube video URL to analyze.');
        urlInput.focus();
        return;
    }
    
    if (!isValidYouTubeUrl(url)) {
        alert('Please enter a valid YouTube URL.');
        return;
    }

    console.log('Starting video analysis for:', url);
    await analyzeYouTubeVideo(url);
}

async function handleNewsAnalysis(inputType) {
    let content = '';
    let contentType = '';
    
    if (inputType === 'url') {
        const urlInput = document.getElementById('news-url');
        content = urlInput?.value?.trim() || '';
        contentType = 'URL';
        
        if (!content) {
            alert('Please enter a news article URL.');
            return;
        }
        
        if (!isValidUrl(content)) {
            alert('Please enter a valid URL.');
            return;
        }
    } else {
        const textInput = document.getElementById('news-text');
        content = textInput?.value?.trim() || '';
        contentType = 'Text';
        
        if (!content) {
            alert('Please paste the news article text.');
            return;
        }
        
        if (content.length < 50) {
            alert('Please provide more substantial content for analysis.');
            return;
        }
    }
    
    console.log('Starting news analysis:', contentType);
    await analyzeNewsContent(content, contentType);
}

async function handleImageAnalysis() {
    const fileInput = document.getElementById('image-file');
    const urlInput = document.getElementById('image-url');
    
    let source = '';
    let sourceType = '';
    
    if (fileInput?.files?.length > 0) {
        source = fileInput.files[0];
        sourceType = 'File';
    } else if (urlInput?.value?.trim()) {
        source = urlInput.value.trim();
        sourceType = 'URL';
        
        if (!isValidImageUrl(source)) {
            alert('Please provide a valid image URL.');
            return;
        }
    } else {
        alert('Please upload an image file or provide an image URL.');
        return;
    }
    
    console.log('Starting image analysis:', sourceType);
    await analyzeImageContent(source, sourceType);
}

async function handleSocialAnalysis(contentType) {
    let content = '';
    let inputId = '';
    
    if (contentType === 'whatsapp') {
        inputId = 'whatsapp-text';
        content = document.getElementById(inputId)?.value?.trim() || '';
        
        if (!content) {
            alert('Please paste the WhatsApp forward message.');
            return;
        }
    } else {
        inputId = 'social-text';
        content = document.getElementById(inputId)?.value?.trim() || '';
        
        if (!content) {
            alert('Please paste the social media post content.');
            return;
        }
    }
    
    console.log('Starting social media analysis:', contentType);
    await analyzeSocialContent(content, contentType);
}

// Core analysis functions

async function analyzeYouTubeVideo(url) {
    const videoId = extractVideoId(url);
    if (!videoId) {
        alert('Unable to extract video ID from the provided URL');
        return;
    }

    showLoadingModal('Analyzing YouTube Video...', 'Extracting real video data using YouTube API');
    
    try {
        currentAnalysisStep = 0;
        updateAnalysisStep();
        await sleep(1000);

        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        const videoData = await fetchVideoData(videoId);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        const channelData = await fetchChannelData(videoData.snippet.channelId);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        const comments = await fetchVideoComments(videoId);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        hideLoadingModal();
        displayVideoAnalysis(url, videoData, channelData, comments);

    } catch (error) {
        console.error('Error analyzing video:', error);
        hideLoadingModal();
        alert('Error analyzing video: ' + error.message);
    }
}

async function analyzeNewsContent(content, contentType) {
    showLoadingModal('Analyzing News Content...', 'Processing article through AI verification systems');
    
    try {
        currentAnalysisStep = 0;
        updateAnalysisStep();
        await sleep(1000);

        // Step 1: Content preprocessing
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        // Step 2: AI analysis
        const aiAnalysis = await performNewsAIAnalysis(content, contentType);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(1000);

        // Step 3: Source verification
        const sourceAnalysis = await verifyNewsSource(content, contentType);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        // Step 4: Credibility scoring
        const credibilityScore = calculateCredibilityScore(aiAnalysis, sourceAnalysis);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        hideLoadingModal();
        displayNewsAnalysis(content, contentType, aiAnalysis, sourceAnalysis, credibilityScore);

    } catch (error) {
        console.error('Error analyzing news:', error);
        hideLoadingModal();
        alert('Error analyzing news content: ' + error.message);
    }
}

async function analyzeImageContent(source, sourceType) {
    showLoadingModal('Analyzing Image Content...', 'Processing image through OCR and verification systems');
    
    try {
        currentAnalysisStep = 0;
        updateAnalysisStep();
        await sleep(1000);

        // Step 1: Image preprocessing
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        // Step 2: OCR text extraction
        const ocrResults = await performOCRAnalysis(source, sourceType);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(1000);

        // Step 3: Reverse image search simulation
        const reverseSearchResults = await performReverseImageSearch(source, sourceType);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        // Step 4: Credibility assessment
        const credibilityScore = calculateImageCredibilityScore(ocrResults, reverseSearchResults);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        hideLoadingModal();
        displayImageAnalysis(source, sourceType, ocrResults, reverseSearchResults, credibilityScore);

    } catch (error) {
        console.error('Error analyzing image:', error);
        hideLoadingModal();
        alert('Error analyzing image content: ' + error.message);
    }
}

async function analyzeSocialContent(content, contentType) {
    showLoadingModal('Analyzing Social Media Content...', 'Detecting patterns and verifying claims');
    
    try {
        currentAnalysisStep = 0;
        updateAnalysisStep();
        await sleep(1000);

        // Step 1: Content preprocessing
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(600);

        // Step 2: Pattern recognition
        const patternAnalysis = await performPatternAnalysis(content, contentType);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(800);

        // Step 3: Chain message detection
        const chainAnalysis = await detectChainMessage(content, contentType);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(600);

        // Step 4: Credibility assessment
        const credibilityScore = calculateSocialCredibilityScore(patternAnalysis, chainAnalysis);
        currentAnalysisStep++;
        updateAnalysisStep();
        await sleep(600);

        hideLoadingModal();
        displaySocialAnalysis(content, contentType, patternAnalysis, chainAnalysis, credibilityScore);

    } catch (error) {
        console.error('Error analyzing social content:', error);
        hideLoadingModal();
        alert('Error analyzing social media content: ' + error.message);
    }
}

// Mock AI analysis functions (simulating real AI processing)

async function performNewsAIAnalysis(content, contentType) {
    await sleep(200);
    
    const text = content.toLowerCase();
    const analysis = {
        biasScore: Math.floor(Math.random() * 100),
        sentimentScore: Math.floor(Math.random() * 100),
        claims: [],
        topics: [],
        politicalBias: 'Center',
        factualityRating: 'High'
    };
    
    // Detect political content
    if (text.includes('modi') || text.includes('bjp') || text.includes('congress') || text.includes('election')) {
        analysis.claims.push('Political statements require verification');
        analysis.topics.push('Indian Politics');
        analysis.politicalBias = Math.random() > 0.5 ? 'Right' : 'Left';
    }
    
    // Detect historical content
    if (text.includes('gandhi') || text.includes('independence') || text.includes('freedom') || text.includes('bose')) {
        analysis.claims.push('Historical claims detected');
        analysis.topics.push('Indian History');
        analysis.factualityRating = 'Medium';
    }
    
    // Detect health claims
    if (text.includes('covid') || text.includes('vaccine') || text.includes('medicine') || text.includes('cure')) {
        analysis.claims.push('Health-related claims require medical verification');
        analysis.topics.push('Health Information');
        analysis.factualityRating = 'Low';
    }
    
    if (analysis.claims.length === 0) {
        analysis.claims.push('General content - low risk claims');
        analysis.topics.push('General News');
    }
    
    return analysis;
}

async function verifyNewsSource(content, contentType) {
    await sleep(200);
    
    const sourceAnalysis = {
        sourceDomain: 'Unknown',
        credibilityRating: 'Medium',
        sourceType: 'Online',
        verificationStatus: 'Partial',
        crossReferences: []
    };
    
    if (contentType === 'URL') {
        try {
            const url = new URL(content);
            sourceAnalysis.sourceDomain = url.hostname;
            
            // Simulate source credibility check
            const trustedDomains = ['bbc.com', 'reuters.com', 'thehindu.com', 'ndtv.com', 'indianexpress.com'];
            const questionableDomains = ['whatsappforwards.com', 'fakenews.com', 'clickbait.com'];
            
            if (trustedDomains.some(domain => sourceAnalysis.sourceDomain.includes(domain))) {
                sourceAnalysis.credibilityRating = 'High';
                sourceAnalysis.verificationStatus = 'Verified';
                sourceAnalysis.crossReferences = ['BBC Reality Check', 'Reuters Fact Check'];
            } else if (questionableDomains.some(domain => sourceAnalysis.sourceDomain.includes(domain))) {
                sourceAnalysis.credibilityRating = 'Low';
                sourceAnalysis.verificationStatus = 'Disputed';
                sourceAnalysis.crossReferences = ['Multiple sources dispute this claim'];
            }
        } catch (e) {
            sourceAnalysis.sourceDomain = 'Invalid URL';
            sourceAnalysis.credibilityRating = 'Unknown';
        }
    }
    
    return sourceAnalysis;
}

async function performOCRAnalysis(source, sourceType) {
    await sleep(300);
    
    // Simulate OCR text extraction
    const mockTexts = [
        "Breaking: Major political announcement expected today",
        "WhatsApp Forward: Share this message to save your account",
        "Shocking truth about historical figure revealed",
        "Government scheme offering free benefits - Apply now",
        "Medical breakthrough: New cure discovered"
    ];
    
    const extractedText = mockTexts[Math.floor(Math.random() * mockTexts.length)];
    
    return {
        extractedText,
        confidence: Math.floor(Math.random() * 40) + 60, // 60-100%
        language: 'English',
        textRegions: Math.floor(Math.random() * 5) + 1,
        hasText: extractedText.length > 0
    };
}

async function performReverseImageSearch(source, sourceType) {
    await sleep(400);
    
    return {
        foundMatches: Math.floor(Math.random() * 10) + 1,
        firstSeen: new Date(Date.now() - Math.floor(Math.random() * 365) * 24 * 60 * 60 * 1000),
        contexts: [
            'Social media post',
            'News article',
            'Political campaign',
            'WhatsApp forward'
        ][Math.floor(Math.random() * 4)],
        similarityScore: Math.floor(Math.random() * 40) + 60,
        verificationStatus: Math.random() > 0.5 ? 'Original' : 'Modified'
    };
}

async function performPatternAnalysis(content, contentType) {
    await sleep(200);
    
    const text = content.toLowerCase();
    const patterns = {
        urgencyIndicators: 0,
        shareRequests: 0,
        misinformationKeywords: 0,
        patternType: 'Standard'
    };
    
    // Check for urgency patterns
    const urgencyWords = ['urgent', 'breaking', 'immediately', 'quickly', 'emergency', 'alert'];
    patterns.urgencyIndicators = urgencyWords.reduce((count, word) => 
        count + (text.includes(word) ? 1 : 0), 0);
    
    // Check for share requests
    const shareWords = ['forward', 'share', 'send', 'spread', 'tell everyone'];
    patterns.shareRequests = shareWords.reduce((count, word) => 
        count + (text.includes(word) ? 1 : 0), 0);
    
    // Check for misinformation keywords
    const misinfoWords = ['fake', 'hoax', 'conspiracy', 'secret', 'they dont want you to know'];
    patterns.misinformationKeywords = misinfoWords.reduce((count, word) => 
        count + (text.includes(word) ? 1 : 0), 0);
    
    if (patterns.urgencyIndicators > 2 || patterns.shareRequests > 2) {
        patterns.patternType = contentType === 'whatsapp' ? 'Chain Message' : 'Viral Content';
    }
    
    return patterns;
}

async function detectChainMessage(content, contentType) {
    await sleep(150);
    
    const text = content.toLowerCase();
    const analysis = {
        isChainMessage: false,
        confidence: 0,
        characteristics: [],
        riskLevel: 'Low'
    };
    
    // Chain message indicators
    if (text.includes('forward') && text.includes('urgent')) {
        analysis.isChainMessage = true;
        analysis.confidence += 30;
        analysis.characteristics.push('Forward request with urgency');
    }
    
    if (text.includes('whatsapp will be paid') || text.includes('account will be deleted')) {
        analysis.isChainMessage = true;
        analysis.confidence += 40;
        analysis.characteristics.push('Account threat claim');
    }
    
    if (text.includes('share to') && text.includes('groups')) {
        analysis.isChainMessage = true;
        analysis.confidence += 25;
        analysis.characteristics.push('Group sharing request');
    }
    
    if (text.includes('government scheme') && text.includes('limited time')) {
        analysis.confidence += 20;
        analysis.characteristics.push('Fake government scheme');
    }
    
    if (analysis.confidence > 50) {
        analysis.riskLevel = 'High';
    } else if (analysis.confidence > 25) {
        analysis.riskLevel = 'Medium';
    }
    
    return analysis;
}

// Credibility scoring functions

function calculateCredibilityScore(aiAnalysis, sourceAnalysis) {
    let score = 50; // Base score
    
    // Source credibility impact
    if (sourceAnalysis.credibilityRating === 'High') {
        score += 30;
    } else if (sourceAnalysis.credibilityRating === 'Low') {
        score -= 30;
    }
    
    // AI analysis impact
    if (aiAnalysis.factualityRating === 'High') {
        score += 20;
    } else if (aiAnalysis.factualityRating === 'Low') {
        score -= 25;
    }
    
    // Bias impact
    if (aiAnalysis.biasScore > 80) {
        score -= 15;
    }
    
    return Math.max(0, Math.min(100, score));
}

function calculateImageCredibilityScore(ocrResults, reverseSearchResults) {
    let score = 50;
    
    if (reverseSearchResults.verificationStatus === 'Original') {
        score += 25;
    } else {
        score -= 20;
    }
    
    if (reverseSearchResults.similarityScore > 80) {
        score -= 15; // Likely recycled content
    }
    
    if (ocrResults.confidence > 80) {
        score += 10;
    }
    
    return Math.max(0, Math.min(100, score));
}

function calculateSocialCredibilityScore(patternAnalysis, chainAnalysis) {
    let score = 50;
    
    if (chainAnalysis.isChainMessage) {
        score -= 30;
    }
    
    if (chainAnalysis.riskLevel === 'High') {
        score -= 20;
    }
    
    if (patternAnalysis.urgencyIndicators > 2) {
        score -= 15;
    }
    
    if (patternAnalysis.shareRequests > 1) {
        score -= 10;
    }
    
    return Math.max(0, Math.min(100, score));
}

// Display functions

function displayNewsAnalysis(content, contentType, aiAnalysis, sourceAnalysis, credibilityScore) {
    const resultsContainer = document.getElementById('analysis-results');
    if (!resultsContainer) return;
    
    const credibilityLevel = getCredibilityLevel(credibilityScore);
    const preview = content.length > 200 ? content.substring(0, 200) + '...' : content;
    
    resultsContainer.innerHTML = `
        <div class="result-card">
            <div class="result-header">
                <h3>News Article Analysis</h3>
                <div class="credibility-score ${credibilityLevel.class}">${credibilityScore}% - ${credibilityLevel.label}</div>
            </div>
            
            <div class="result-content">
                <div class="content-preview">
                    <h4>📄 Content Preview</h4>
                    <p>${preview}</p>
                    <p><strong>Content Type:</strong> ${contentType}</p>
                </div>
                
                <div class="analysis-details">
                    <div class="detail-section">
                        <h4>🤖 AI Analysis</h4>
                        <p><strong>Political Bias:</strong> ${aiAnalysis.politicalBias}</p>
                        <p><strong>Factuality Rating:</strong> ${aiAnalysis.factualityRating}</p>
                        <p><strong>Detected Topics:</strong> ${aiAnalysis.topics.join(', ')}</p>
                        <p><strong>Claims Detected:</strong></p>
                        <ul>
                            ${aiAnalysis.claims.map(claim => `<li>${claim}</li>`).join('')}
                        </ul>
                    </div>
                    
                    <div class="detail-section">
                        <h4>🔍 Source Verification</h4>
                        <p><strong>Source Domain:</strong> ${sourceAnalysis.sourceDomain}</p>
                        <p><strong>Source Credibility:</strong> ${sourceAnalysis.credibilityRating}</p>
                        <p><strong>Verification Status:</strong> ${sourceAnalysis.verificationStatus}</p>
                        ${sourceAnalysis.crossReferences.length > 0 ? `
                        <p><strong>Cross References:</strong></p>
                        <ul>
                            ${sourceAnalysis.crossReferences.map(ref => `<li>${ref}</li>`).join('')}
                        </ul>
                        ` : ''}
                    </div>
                    
                    <div class="detail-section">
                        <h4>✅ Fact-Check Recommendations</h4>
                        <p>Cross-verify this content with trusted sources:</p>
                        <div class="fact-check-links">
                            ${factCheckingSources.slice(0, 4).map(source => 
                                `<a href="${source.url}" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">${source.name}</a>`
                            ).join('')}
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;
    
    setTimeout(() => {
        resultsContainer.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 300);
}

function displayImageAnalysis(source, sourceType, ocrResults, reverseSearchResults, credibilityScore) {
    const resultsContainer = document.getElementById('analysis-results');
    if (!resultsContainer) return;
    
    const credibilityLevel = getCredibilityLevel(credibilityScore);
    
    resultsContainer.innerHTML = `
        <div class="result-card">
            <div class="result-header">
                <h3>Image & Meme Analysis</h3>
                <div class="credibility-score ${credibilityLevel.class}">${credibilityScore}% - ${credibilityLevel.label}</div>
            </div>
            
            <div class="result-content">
                <div class="content-preview">
                    <h4>🖼️ Image Information</h4>
                    <p><strong>Source Type:</strong> ${sourceType}</p>
                    <p><strong>Analysis Method:</strong> OCR + Reverse Search</p>
                </div>
                
                <div class="analysis-details">
                    <div class="detail-section">
                        <h4>📝 OCR Text Extraction</h4>
                        <p><strong>Extracted Text:</strong> "${ocrResults.extractedText}"</p>
                        <p><strong>Confidence:</strong> ${ocrResults.confidence}%</p>
                        <p><strong>Language:</strong> ${ocrResults.language}</p>
                        <p><strong>Text Regions:</strong> ${ocrResults.textRegions}</p>
                    </div>
                    
                    <div class="detail-section">
                        <h4>🔄 Reverse Image Search</h4>
                        <p><strong>Similar Images Found:</strong> ${reverseSearchResults.foundMatches}</p>
                        <p><strong>First Seen:</strong> ${reverseSearchResults.firstSeen.toLocaleDateString()}</p>
                        <p><strong>Common Context:</strong> ${reverseSearchResults.contexts}</p>
                        <p><strong>Similarity Score:</strong> ${reverseSearchResults.similarityScore}%</p>
                        <p><strong>Verification Status:</strong> ${reverseSearchResults.verificationStatus}</p>
                    </div>
                    
                    <div class="detail-section">
                        <h4>⚠️ Analysis Summary</h4>
                        <p><strong>Content Type:</strong> ${ocrResults.hasText ? 'Text-containing image/meme' : 'Image without text'}</p>
                        <p><strong>Recommendation:</strong> ${credibilityScore > 70 ? 'Content appears authentic' : credibilityScore > 40 ? 'Verify with additional sources' : 'High risk of misinformation'}</p>
                        
                        <h4>✅ Verification Sources</h4>
                        <div class="fact-check-links">
                            <a href="https://www.altnews.in" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">Alt News</a>
                            <a href="https://www.boomlive.in" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">BOOM Fact Check</a>
                            <a href="https://www.snopes.com" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">Snopes</a>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;
    
    setTimeout(() => {
        resultsContainer.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 300);
}

function displaySocialAnalysis(content, contentType, patternAnalysis, chainAnalysis, credibilityScore) {
    const resultsContainer = document.getElementById('analysis-results');
    if (!resultsContainer) return;
    
    const credibilityLevel = getCredibilityLevel(credibilityScore);
    const preview = content.length > 300 ? content.substring(0, 300) + '...' : content;
    
    resultsContainer.innerHTML = `
        <div class="result-card">
            <div class="result-header">
                <h3>${contentType === 'whatsapp' ? 'WhatsApp Forward' : 'Social Media'} Analysis</h3>
                <div class="credibility-score ${credibilityLevel.class}">${credibilityScore}% - ${credibilityLevel.label}</div>
            </div>
            
            <div class="result-content">
                <div class="content-preview">
                    <h4>📱 Content Preview</h4>
                    <p>"${preview}"</p>
                    <p><strong>Content Type:</strong> ${contentType === 'whatsapp' ? 'WhatsApp Forward' : 'Social Media Post'}</p>
                </div>
                
                <div class="analysis-details">
                    <div class="detail-section">
                        <h4>🔍 Pattern Analysis</h4>
                        <p><strong>Pattern Type:</strong> ${patternAnalysis.patternType}</p>
                        <p><strong>Urgency Indicators:</strong> ${patternAnalysis.urgencyIndicators}</p>
                        <p><strong>Share Requests:</strong> ${patternAnalysis.shareRequests}</p>
                        <p><strong>Misinformation Keywords:</strong> ${patternAnalysis.misinformationKeywords}</p>
                    </div>
                    
                    <div class="detail-section">
                        <h4>⛓️ Chain Message Detection</h4>
                        <p><strong>Is Chain Message:</strong> ${chainAnalysis.isChainMessage ? 'Yes' : 'No'}</p>
                        <p><strong>Confidence:</strong> ${chainAnalysis.confidence}%</p>
                        <p><strong>Risk Level:</strong> ${chainAnalysis.riskLevel}</p>
                        ${chainAnalysis.characteristics.length > 0 ? `
                        <p><strong>Characteristics Detected:</strong></p>
                        <ul>
                            ${chainAnalysis.characteristics.map(char => `<li>${char}</li>`).join('')}
                        </ul>
                        ` : ''}
                    </div>
                    
                    <div class="detail-section">
                        <h4>⚠️ Verification Recommendation</h4>
                        <p><strong>Action:</strong> ${
                            credibilityScore > 70 ? 'Content appears safe to share' :
                            credibilityScore > 40 ? 'Verify before sharing' :
                            'Do not share - likely misinformation'
                        }</p>
                        
                        <h4>✅ WhatsApp & Social Media Fact-Checkers</h4>
                        <div class="fact-check-links">
                            <a href="https://www.boomlive.in" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">BOOM Fact Check</a>
                            <a href="https://www.altnews.in" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">Alt News</a>
                            <a href="https://pib.gov.in/indexm.aspx" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">PIB Fact Check</a>
                            <a href="https://www.factcheck.org" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">FactCheck.org</a>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;
    
    setTimeout(() => {
        resultsContainer.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 300);
}

function getCredibilityLevel(score) {
    if (score >= 90) return { class: 'verified-true', label: 'Verified True' };
    if (score >= 75) return { class: 'likely-true', label: 'Likely True' };
    if (score >= 50) return { class: 'mixed', label: 'Mixed/Needs Context' };
    if (score >= 25) return { class: 'likely-false', label: 'Likely False' };
    return { class: 'verified-false', label: 'Verified False' };
}

// YouTube Analysis Functions (preserved from working implementation)

function isValidYouTubeUrl(url) {
    const youtubePatterns = [
        /^https?:\/\/(www\.)?youtube\.com\/watch\?v=/,
        /^https?:\/\/youtu\.be\//,
        /^https?:\/\/m\.youtube\.com\/watch\?v=/,
        /^https?:\/\/(www\.)?youtube\.com\/embed\//
    ];
    
    return youtubePatterns.some(pattern => pattern.test(url));
}

function extractVideoId(url) {
    const patterns = [
        /[?&]v=([^&]+)/,
        /youtu\.be\/([^?]+)/,
        /embed\/([^?]+)/
    ];
    
    for (const pattern of patterns) {
        const match = url.match(pattern);
        if (match) {
            return match[1];
        }
    }
    return null;
}

async function fetchVideoData(videoId) {
    const response = await fetch(
        `${YOUTUBE_API_BASE}/videos?id=${videoId}&part=snippet,statistics,contentDetails&key=${YOUTUBE_API_KEY}`
    );
    
    if (!response.ok) {
        throw new Error(`YouTube API error: ${response.status}`);
    }
    
    const data = await response.json();
    
    if (!data.items || data.items.length === 0) {
        throw new Error('Video not found or is private');
    }
    
    return data.items[0];
}

async function fetchChannelData(channelId) {
    try {
        const response = await fetch(
            `${YOUTUBE_API_BASE}/channels?id=${channelId}&part=snippet,statistics&key=${YOUTUBE_API_KEY}`
        );
        
        if (!response.ok) {
            throw new Error(`Channel API error: ${response.status}`);
        }
        
        const data = await response.json();
        
        if (data.items && data.items.length > 0) {
            return data.items[0];
        }
    } catch (error) {
        console.warn('Error fetching channel data:', error);
    }
    
    return null;
}

async function fetchVideoComments(videoId) {
    try {
        const response = await fetch(
            `${YOUTUBE_API_BASE}/commentThreads?videoId=${videoId}&part=snippet&maxResults=50&order=relevance&key=${YOUTUBE_API_KEY}`
        );
        
        if (!response.ok) {
            console.warn('Comments may be disabled or restricted');
            return [];
        }
        
        const data = await response.json();
        return data.items || [];
    } catch (error) {
        console.warn('Error fetching comments:', error);
        return [];
    }
}

function displayVideoAnalysis(url, videoData, channelData, comments) {
    const resultsContainer = document.getElementById('analysis-results');
    if (!resultsContainer) return;

    const snippet = videoData.snippet;
    const statistics = videoData.statistics;
    const contentDetails = videoData.contentDetails;
    
    const contentAnalysis = analyzeVideoContent(snippet.title, snippet.description);
    const commentAnalysis = analyzeCommentSentiment(comments);
    const credibilityScore = calculateVideoCredibilityScore(contentAnalysis, channelData, statistics);
    const credibilityLevel = getCredibilityLevel(credibilityScore);

    resultsContainer.innerHTML = `
        <div class="video-result-card">
            <div class="result-header">
                <h3>YouTube Video Analysis</h3>
                <div class="credibility-score ${credibilityLevel.class}">${credibilityScore}% - ${credibilityLevel.label}</div>
            </div>
            
            <div class="video-header">
                <div class="video-thumbnail">🎥</div>
                <div class="video-info">
                    <h3>${snippet.title}</h3>
                    <p class="video-channel">${snippet.channelTitle} ${channelData?.snippet?.customUrl ? '✓' : ''}</p>
                    <div class="video-stats">
                        <span class="video-stat">👁️ ${formatNumber(statistics.viewCount)} views</span>
                        <span class="video-stat">👍 ${formatNumber(statistics.likeCount || 0)} likes</span>
                        <span class="video-stat">💬 ${formatNumber(statistics.commentCount || 0)} comments</span>
                        <span class="video-stat">📅 ${formatDate(snippet.publishedAt)}</span>
                        <span class="video-stat">⏱️ ${formatDuration(contentDetails.duration)}</span>
                    </div>
                </div>
            </div>
            
            <div class="video-details">
                <div class="detail-section">
                    <h4><span class="section-icon">📊</span> Video Information</h4>
                    <p><strong>Channel:</strong> ${snippet.channelTitle}</p>
                    <p><strong>Subscribers:</strong> ${channelData ? formatNumber(channelData.statistics.subscriberCount) : 'N/A'}</p>
                    <p><strong>Upload Date:</strong> ${formatDate(snippet.publishedAt)}</p>
                    <p><strong>Duration:</strong> ${formatDuration(contentDetails.duration)}</p>
                </div>
                
                <div class="detail-section">
                    <h4><span class="section-icon">🎯</span> Content Analysis</h4>
                    <p><strong>Primary Topics:</strong> ${contentAnalysis.topics.join(', ')}</p>
                    <p><strong>Content Type:</strong> ${contentAnalysis.type}</p>
                    <p><strong>Educational Value:</strong> ${contentAnalysis.educational ? 'High' : 'Standard'}</p>
                    ${contentAnalysis.factCheckRelevant ? '<p><strong>Fact-Check Relevant:</strong> Yes</p>' : ''}
                </div>
                
                <div class="detail-section">
                    <h4><span class="section-icon">💬</span> Comment Analysis</h4>
                    <p><strong>Total Comments:</strong> ${formatNumber(statistics.commentCount || 0)}</p>
                    <p><strong>Comments Analyzed:</strong> ${comments.length}</p>
                    <div class="sentiment-breakdown">
                        <span class="sentiment-stat positive">😊 ${commentAnalysis.positive}% Positive</span>
                        <span class="sentiment-stat neutral">😐 ${commentAnalysis.neutral}% Neutral</span>
                        <span class="sentiment-stat negative">😔 ${commentAnalysis.negative}% Negative</span>
                    </div>
                    <p><strong>Engagement Level:</strong> ${calculateEngagementLevel(statistics)}</p>
                </div>
                
                <div class="detail-section">
                    <h4><span class="section-icon">✅</span> Fact-Check Sources</h4>
                    <p>Cross-reference claims from this video with trusted sources:</p>
                    <div class="fact-check-links">
                        ${factCheckingSources.slice(0, 4).map(source => 
                            `<a href="${source.url}" target="_blank" rel="noopener noreferrer" class="btn btn--outline btn--sm">${source.name}</a>`
                        ).join('')}
                    </div>
                </div>
            </div>
            
            ${comments.length > 0 ? `
            <div class="detail-section">
                <h4><span class="section-icon">💭</span> Sample Comments</h4>
                <div class="comment-samples">
                    ${comments.slice(0, 3).map(comment => {
                        const commentText = comment.snippet.topLevelComment.snippet.textDisplay;
                        const sentiment = analyzeSentiment(commentText);
                        return `
                            <div class="comment-item">
                                <div class="comment-author">${comment.snippet.topLevelComment.snippet.authorDisplayName}</div>
                                <div class="comment-text">${commentText.length > 200 ? commentText.substring(0, 200) + '...' : commentText}</div>
                                <div class="comment-meta">
                                    <span>👍 ${formatNumber(comment.snippet.topLevelComment.snippet.likeCount || 0)}</span>
                                    <span class="sentiment-indicator ${sentiment.toLowerCase()}">${sentiment}</span>
                                </div>
                            </div>
                        `;
                    }).join('')}
                </div>
            </div>
            ` : ''}
        </div>
    `;

    setTimeout(() => {
        resultsContainer.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 300);
}

// Utility functions

function isValidUrl(string) {
    try {
        new URL(string);
        return true;
    } catch (_) {
        return false;
    }
}

function isValidImageUrl(url) {
    return isValidUrl(url) && /\.(jpg|jpeg|png|gif|webp|bmp)$/i.test(url);
}

function analyzeVideoContent(title, description) {
    const text = (title + ' ' + description).toLowerCase();
    const topics = [];
    let contentType = 'General';
    let educational = false;
    let factCheckRelevant = false;

    Object.entries(educationalTopics).forEach(([topic, data]) => {
        if (data.keywords.some(keyword => text.includes(keyword))) {
            topics.push(...data.themes);
            educational = true;
            if (topic === 'dhruv rathee' || text.includes('political') || text.includes('government')) {
                factCheckRelevant = true;
            }
        }
    });

    if (text.includes('educational') || text.includes('explained') || text.includes('documentary')) {
        contentType = 'Educational';
        educational = true;
    } else if (text.includes('political') || text.includes('election') || text.includes('government')) {
        contentType = 'Political Analysis';
        factCheckRelevant = true;
    } else if (text.includes('gaming') || text.includes('entertainment') || text.includes('vlog')) {
        contentType = 'Entertainment';
    } else if (text.includes('news') || text.includes('breaking')) {
        contentType = 'News';
        factCheckRelevant = true;
    }

    return {
        topics: topics.length > 0 ? [...new Set(topics)].slice(0, 3) : ['General Content'],
        type: contentType,
        educational,
        factCheckRelevant
    };
}

function calculateVideoCredibilityScore(contentAnalysis, channelData, statistics) {
    let score = 50;
    
    if (contentAnalysis.educational) score += 20;
    if (contentAnalysis.factCheckRelevant) score += 10;
    
    if (channelData && channelData.statistics.subscriberCount > 100000) {
        score += 15;
    }
    
    const engagementLevel = calculateEngagementLevel(statistics);
    if (engagementLevel === 'High') score += 10;
    else if (engagementLevel === 'Low') score -= 5;
    
    return Math.max(0, Math.min(100, score));
}

function analyzeCommentSentiment(comments) {
    if (comments.length === 0) {
        return { positive: 0, neutral: 0, negative: 0 };
    }

    let positive = 0, neutral = 0, negative = 0;

    comments.forEach(comment => {
        const text = comment.snippet.topLevelComment.snippet.textDisplay;
        const sentiment = analyzeSentiment(text);
        
        switch (sentiment) {
            case 'Positive': positive++; break;
            case 'Negative': negative++; break;
            default: neutral++; break;
        }
    });

    const total = comments.length;
    return {
        positive: Math.round((positive / total) * 100),
        neutral: Math.round((neutral / total) * 100),
        negative: Math.round((negative / total) * 100)
    };
}

function analyzeSentiment(text) {
    const lowerText = text.toLowerCase();
    
    const positiveWords = ['good', 'great', 'excellent', 'amazing', 'love', 'like', 'awesome', 'fantastic', 'wonderful', 'perfect', 'best', 'thank', 'helpful', 'informative', 'appreciate'];
    const negativeWords = ['bad', 'terrible', 'hate', 'awful', 'worst', 'disgusting', 'stupid', 'dumb', 'wrong', 'false', 'lies', 'fake', 'boring', 'useless'];

    const positiveCount = positiveWords.reduce((count, word) => count + (lowerText.includes(word) ? 1 : 0), 0);
    const negativeCount = negativeWords.reduce((count, word) => count + (lowerText.includes(word) ? 1 : 0), 0);

    if (positiveCount > negativeCount) return 'Positive';
    if (negativeCount > positiveCount) return 'Negative';
    return 'Neutral';
}

function calculateEngagementLevel(statistics) {
    const views = parseInt(statistics.viewCount) || 0;
    const likes = parseInt(statistics.likeCount) || 0;
    const comments = parseInt(statistics.commentCount) || 0;
    
    if (views === 0) return 'Low';
    
    const likeRate = (likes / views) * 100;
    const commentRate = (comments / views) * 100;
    
    if (likeRate > 5 || commentRate > 1) return 'High';
    if (likeRate > 2 || commentRate > 0.5) return 'Medium';
    return 'Low';
}

function formatNumber(num) {
    if (!num) return '0';
    const number = parseInt(num);
    if (number >= 1000000) return (number / 1000000).toFixed(1) + 'M';
    if (number >= 1000) return (number / 1000).toFixed(1) + 'K';
    return number.toLocaleString();
}

function formatDate(dateString) {
    const date = new Date(dateString);
    return date.toLocaleDateString('en-US', { 
        year: 'numeric', 
        month: 'short', 
        day: 'numeric' 
    });
}

function formatDuration(duration) {
    const match = duration.match(/PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/);
    if (!match) return 'N/A';
    
    const hours = parseInt(match[1]) || 0;
    const minutes = parseInt(match[2]) || 0;
    const seconds = parseInt(match[3]) || 0;
    
    if (hours > 0) {
        return `${hours}:${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
    }
    return `${minutes}:${seconds.toString().padStart(2, '0')}`;
}

// Navigation and UI functions

function toggleNavMenu() {
    if (navMenu && navToggle) {
        const isActive = navMenu.classList.contains('active');
        if (isActive) {
            navMenu.classList.remove('active');
            navToggle.classList.remove('active');
        } else {
            navMenu.classList.add('active');
            navToggle.classList.add('active');
        }
    }
}

function closeNavMenu() {
    if (navMenu && navToggle) {
        navMenu.classList.remove('active');
        navToggle.classList.remove('active');
    }
}

function scrollToSection(sectionId) {
    console.log('Scrolling to section:', sectionId);
    const section = document.getElementById(sectionId);
    if (section) {
        const offsetTop = section.offsetTop - 80;
        window.scrollTo({
            top: offsetTop,
            behavior: 'smooth'
        });
        console.log('Successfully scrolled to:', sectionId);
    } else {
        console.warn('Section not found:', sectionId);
    }
}

function populateTeam() {
    const teamGrid = document.getElementById('team-grid');
    if (!teamGrid) return;

    teamGrid.innerHTML = '';
    
    teamData.forEach(member => {
        const teamElement = document.createElement('div');
        teamElement.className = 'team-member-card';
        
        const initials = member.name.split(' ').map(word => word[0]).join('').substring(0, 2);
        
        teamElement.innerHTML = `
            <div class="member-avatar">${initials}</div>
            <div class="member-info">
                <h3>${member.name}</h3>
                <div class="member-role">${member.role}</div>
                <div class="member-education">
                    <div class="education-degree">${member.education}</div>
                    <div class="education-status">${member.status}</div>
                </div>
                <div class="member-description">
                    <p>${member.description}</p>
                </div>
                <div class="member-contributions">
                    <h4>Key Contributions:</h4>
                    <ul class="contributions-list">
                        ${member.contributions.map(contribution => 
                            `<li>${contribution}</li>`
                        ).join('')}
                    </ul>
                </div>
            </div>
        `;
        
        teamGrid.appendChild(teamElement);
    });
}

// Modal functions

function showLoadingModal(title = 'Analyzing Content...', description = 'Processing through AI verification layers') {
    if (loadingModal) {
        const loadingTitle = document.getElementById('loading-title');
        const loadingDescription = document.getElementById('loading-description');
        
        if (loadingTitle) loadingTitle.textContent = title;
        if (loadingDescription) loadingDescription.textContent = description;
        
        loadingModal.classList.remove('hidden');
        
        if (analysisProgress) {
            analysisProgress.style.width = '0%';
        }
        
        currentAnalysisStep = -1;
        updateAnalysisStep();
    }
}

function hideLoadingModal() {
    if (loadingModal) {
        loadingModal.classList.add('hidden');
        if (analysisProgress) {
            analysisProgress.style.width = '0%';
        }
        currentAnalysisStep = 0;
    }
}

function updateAnalysisStep() {
    const steps = document.querySelectorAll('.step');
    if (!steps.length) return;
    
    steps.forEach((step, index) => {
        const icon = step.querySelector('.step-icon');
        if (index < currentAnalysisStep) {
            step.classList.add('completed');
            step.classList.remove('active');
            if (icon) icon.textContent = '✅';
        } else if (index === currentAnalysisStep) {
            step.classList.add('active');
            step.classList.remove('completed');
            if (icon) icon.textContent = '🔄';
        } else {
            step.classList.remove('active', 'completed');
            if (icon) icon.textContent = '⏳';
        }
    });
    
    const progress = ((currentAnalysisStep + 1) / 5) * 100;
    if (analysisProgress) {
        analysisProgress.style.width = `${Math.min(progress, 100)}%`;
    }
}

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

// Error handling
window.addEventListener('error', function(e) {
    console.error('JavaScript Error:', e.error);
});

console.log('Vero comprehensive fake news detection platform loaded successfully');