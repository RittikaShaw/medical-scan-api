-- AI Chat Application with OCR - Database Schema for Supabase

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Chat sessions table
CREATE TABLE public.chat_sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES auth.users(id) ON DELETE CASCADE,
    session_name VARCHAR(255),
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    ended_at TIMESTAMP WITH TIME ZONE
);

-- 2. Chat messages table
CREATE TABLE public.chat_messages (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES public.chat_sessions(id) ON DELETE CASCADE,
    sender_type VARCHAR(10) NOT NULL CHECK (sender_type IN ('user', 'bot')),
    message_type VARCHAR(20) NOT NULL DEFAULT 'text', -- 'text', 'image', 'ocr_result'
    content TEXT,
    metadata JSONB, -- Store additional data like OCR confidence, processing time, etc.
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 3. Uploaded images table
CREATE TABLE public.uploaded_images (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES public.chat_sessions(id) ON DELETE CASCADE,
    message_id UUID REFERENCES public.chat_messages(id) ON DELETE CASCADE,
    file_name VARCHAR(255) NOT NULL,
    file_url TEXT NOT NULL,
    file_size BIGINT,
    mime_type VARCHAR(100),
    width INTEGER,
    height INTEGER,
    uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 4. OCR results table
CREATE TABLE public.ocr_results (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    image_id UUID NOT NULL REFERENCES public.uploaded_images(id) ON DELETE CASCADE,
    message_id UUID REFERENCES public.chat_messages(id) ON DELETE SET NULL,
    extracted_text TEXT,
    confidence_score DECIMAL(5,2),
    language VARCHAR(10) DEFAULT 'eng',
    word_count INTEGER,
    processing_time_ms INTEGER,
    ocr_metadata JSONB, -- Store bounding boxes, word positions, etc.
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 5. Chat flow states (to track conversation state)
CREATE TABLE public.chat_states (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID NOT NULL REFERENCES public.chat_sessions(id) ON DELETE CASCADE,
    current_state VARCHAR(50) NOT NULL DEFAULT 'greeting', -- 'greeting', 'awaiting_image', 'processing', 'completed'
    context JSONB, -- Store any context data needed for the conversation
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(session_id)
);

-- 6. User preferences
CREATE TABLE public.user_preferences (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    preferred_language VARCHAR(10) DEFAULT 'eng',
    auto_detect_language BOOLEAN DEFAULT true,
    save_history BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(user_id)
);

-- INDEXES for performance
CREATE INDEX idx_chat_messages_session_id ON public.chat_messages(session_id);
CREATE INDEX idx_chat_messages_created_at ON public.chat_messages(created_at DESC);
CREATE INDEX idx_uploaded_images_session_id ON public.uploaded_images(session_id);
CREATE INDEX idx_ocr_results_image_id ON public.ocr_results(image_id);
CREATE INDEX idx_chat_sessions_user_id ON public.chat_sessions(user_id);
CREATE INDEX idx_chat_states_session_id ON public.chat_states(session_id);

-- FUNCTIONS AND TRIGGERS

-- Update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_chat_sessions_updated_at BEFORE UPDATE ON public.chat_sessions
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_user_preferences_updated_at BEFORE UPDATE ON public.user_preferences
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Function to create a new chat session
CREATE OR REPLACE FUNCTION create_chat_session(p_user_id UUID, p_session_name VARCHAR DEFAULT NULL)
RETURNS UUID AS $$
DECLARE
    v_session_id UUID;
    v_session_name VARCHAR;
BEGIN
    -- Generate session name if not provided
    IF p_session_name IS NULL THEN
        v_session_name := 'Chat ' || TO_CHAR(NOW(), 'YYYY-MM-DD HH24:MI');
    ELSE
        v_session_name := p_session_name;
    END IF;
    
    -- Create new session
    INSERT INTO public.chat_sessions (user_id, session_name)
    VALUES (p_user_id, v_session_name)
    RETURNING id INTO v_session_id;
    
    -- Initialize chat state
    INSERT INTO public.chat_states (session_id, current_state)
    VALUES (v_session_id, 'greeting');
    
    -- Send greeting message
    INSERT INTO public.chat_messages (session_id, sender_type, message_type, content)
    VALUES (v_session_id, 'bot', 'text', 'Hello! I can help you extract text from images. Please upload an image to get started.');
    
    RETURN v_session_id;
END;
$$ LANGUAGE plpgsql;

-- Function to handle image upload and trigger OCR
CREATE OR REPLACE FUNCTION process_image_upload(
    p_session_id UUID,
    p_file_name VARCHAR,
    p_file_url TEXT,
    p_file_size BIGINT,
    p_mime_type VARCHAR
)
RETURNS UUID AS $$
DECLARE
    v_image_id UUID;
    v_user_message_id UUID;
    v_bot_message_id UUID;
BEGIN
    -- Create user message for image upload
    INSERT INTO public.chat_messages (session_id, sender_type, message_type, content)
    VALUES (p_session_id, 'user', 'image', 'Uploaded image: ' || p_file_name)
    RETURNING id INTO v_user_message_id;
    
    -- Store image details
    INSERT INTO public.uploaded_images (session_id, message_id, file_name, file_url, file_size, mime_type)
    VALUES (p_session_id, v_user_message_id, p_file_name, p_file_url, p_file_size, p_mime_type)
    RETURNING id INTO v_image_id;
    
    -- Update chat state
    UPDATE public.chat_states
    SET current_state = 'processing',
        context = jsonb_build_object('image_id', v_image_id)
    WHERE session_id = p_session_id;
    
    -- Create bot acknowledgment message
    INSERT INTO public.chat_messages (session_id, sender_type, message_type, content)
    VALUES (p_session_id, 'bot', 'text', 'I received your image. Processing it now...')
    RETURNING id INTO v_bot_message_id;
    
    RETURN v_image_id;
END;
$$ LANGUAGE plpgsql;

-- Function to store OCR results
CREATE OR REPLACE FUNCTION store_ocr_result(
    p_image_id UUID,
    p_extracted_text TEXT,
    p_confidence DECIMAL,
    p_language VARCHAR,
    p_word_count INTEGER,
    p_processing_time INTEGER
)
RETURNS UUID AS $$
DECLARE
    v_session_id UUID;
    v_message_id UUID;
    v_ocr_id UUID;
BEGIN
    -- Get session_id from image
    SELECT session_id INTO v_session_id
    FROM public.uploaded_images
    WHERE id = p_image_id;
    
    -- Create bot message with OCR result
    INSERT INTO public.chat_messages (session_id, sender_type, message_type, content, metadata)
    VALUES (
        v_session_id, 
        'bot', 
        'ocr_result', 
        CASE 
            WHEN p_extracted_text IS NOT NULL AND LENGTH(p_extracted_text) > 0 
            THEN 'Here''s the text I extracted from your image: ' || E'\n\n' || p_extracted_text
            ELSE 'I couldn''t extract any text from this image. Please try uploading a clearer image.'
        END,
        jsonb_build_object(
            'confidence', p_confidence,
            'word_count', p_word_count,
            'language', p_language,
            'processing_time_ms', p_processing_time
        )
    )
    RETURNING id INTO v_message_id;
    
    -- Store OCR result
    INSERT INTO public.ocr_results (
        image_id, message_id, extracted_text, confidence_score, 
        language, word_count, processing_time_ms
    )
    VALUES (
        p_image_id, v_message_id, p_extracted_text, p_confidence,
        p_language, p_word_count, p_processing_time
    )
    RETURNING id INTO v_ocr_id;
    
    -- Update chat state
    UPDATE public.chat_states
    SET current_state = 'awaiting_image',
        context = jsonb_build_object('last_ocr_id', v_ocr_id)
    WHERE session_id = v_session_id;
    
    -- Add follow-up message
    INSERT INTO public.chat_messages (session_id, sender_type, message_type, content)
    VALUES (v_session_id, 'bot', 'text', 'Would you like to upload another image?');
    
    RETURN v_ocr_id;
END;
$$ LANGUAGE plpgsql;

-- Row Level Security (RLS) Policies

-- Enable RLS on all tables
ALTER TABLE public.chat_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.uploaded_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ocr_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chat_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_preferences ENABLE ROW LEVEL SECURITY;

-- Chat sessions policies
CREATE POLICY "Users can view own chat sessions" ON public.chat_sessions
    FOR SELECT USING (auth.uid() = user_id);

CREATE POLICY "Users can create own chat sessions" ON public.chat_sessions
    FOR INSERT WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Users can update own chat sessions" ON public.chat_sessions
    FOR UPDATE USING (auth.uid() = user_id);

-- Chat messages policies
CREATE POLICY "Users can view messages in their sessions" ON public.chat_messages
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM public.chat_sessions
            WHERE id = chat_messages.session_id
            AND user_id = auth.uid()
        )
    );

CREATE POLICY "Users can create messages in their sessions" ON public.chat_messages
    FOR INSERT WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.chat_sessions
            WHERE id = chat_messages.session_id
            AND user_id = auth.uid()
        )
    );

-- Similar policies for other tables
CREATE POLICY "Users can view own uploaded images" ON public.uploaded_images
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM public.chat_sessions
            WHERE id = uploaded_images.session_id
            AND user_id = auth.uid()
        )
    );

CREATE POLICY "Users can upload images to own sessions" ON public.uploaded_images
    FOR INSERT WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.chat_sessions
            WHERE id = uploaded_images.session_id
            AND user_id = auth.uid()
        )
    );

CREATE POLICY "Users can view OCR results for their images" ON public.ocr_results
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM public.uploaded_images ui
            JOIN public.chat_sessions cs ON ui.session_id = cs.id
            WHERE ui.id = ocr_results.image_id
            AND cs.user_id = auth.uid()
        )
    );